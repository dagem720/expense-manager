import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from core.cookies import clear_auth_cookies, set_auth_cookies
from core.views import EnvelopeMixin

from .models import EmailOTP
from .otp import generate_otp
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    ResendOTPSerializer,
    ResetPasswordSerializer,
    UserSerializer,
    VerifyEmailSerializer,
    VerifyResetCodeSerializer,
)

User = get_user_model()
logger = logging.getLogger("expense_manager")


class EmailNotVerified(PermissionDenied):
    default_code = "email_not_verified"
    default_detail = "Please verify your email before logging in."


def _issue_tokens_response(request, user, status_code):
    refresh = RefreshToken.for_user(user)
    response = Response(UserSerializer(user).data, status=status_code)
    set_auth_cookies(response, access_token=str(refresh.access_token), refresh_token=str(refresh))
    get_token(request)  # ensures the CSRF cookie is (re)issued alongside the new session
    return response


def _blacklist_all_tokens(user):
    """Invalidates every outstanding refresh token for `user` — used by both
    change-password and reset-password so neither leaves old sessions alive."""
    outstanding = OutstandingToken.objects.filter(user=user)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=t) for t in outstanding if not hasattr(t, "blacklistedtoken")],
        ignore_conflicts=True,
    )


class RegisterView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @transaction.atomic
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        generate_otp(user, EmailOTP.PURPOSE_VERIFY_EMAIL)
        logger.info("user registered, awaiting verification", extra={"extra_fields": {"user_id": user.pk}})
        return Response({"email": user.email}, status=status.HTTP_201_CREATED)


class VerifyEmailView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        user.is_active = True
        user.save(update_fields=["is_active"])
        logger.info("email verified", extra={"extra_fields": {"user_id": user.pk}})

        return _issue_tokens_response(request, user, status.HTTP_200_OK)


class ResendOTPView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = User.objects.filter(email=serializer.validated_data["email"].strip().lower(), is_active=False).first()
        if user is not None:
            generate_otp(user, EmailOTP.PURPOSE_VERIFY_EMAIL)

        # Same response whether or not the account exists — no enumeration.
        return Response({"detail": "If that account needs verifying, a new code has been sent."})


class LoginView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        user = User.objects.filter(email=email).first()
        if user is None or not user.check_password(password):
            raise AuthenticationFailed("Invalid email or password.")
        if not user.is_active:
            raise EmailNotVerified()

        return _issue_tokens_response(request, user, status.HTTP_200_OK)


class ForgotPasswordView(EnvelopeMixin, APIView):
    """
    Chosen deliberately over the standard "same response either way"
    anti-enumeration pattern: this app tells the caller outright when the
    email has no account (ForgotPasswordSerializer.validate_email), trading
    away that hardening for a clearer "why didn't I get an email" UX. If
    this were ever internet-facing at scale, the silent-generic-response
    version would be the safer default.
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = User.objects.get(email=serializer.validated_data["email"], is_active=True)
        generate_otp(user, EmailOTP.PURPOSE_PASSWORD_RESET)

        return Response({"detail": "Reset code sent."})


class VerifyResetCodeView(EnvelopeMixin, APIView):
    """Lets the frontend confirm the reset code before asking for a new
    password, without spending the code — ResetPasswordView still does the
    real (consuming) check when the form is actually submitted."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = VerifyResetCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response({"detail": "Code confirmed."})


class ResetPasswordView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @transaction.atomic
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        _blacklist_all_tokens(user)
        logger.info("password reset via OTP", extra={"extra_fields": {"user_id": user.pk}})

        return Response({"detail": "Password reset. Please log in again."})


class RefreshView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get("refresh_token")
        if not raw_refresh:
            raise AuthenticationFailed("No refresh token was provided.")

        try:
            refresh = RefreshToken(raw_refresh)
            user_id = refresh["user_id"]
            new_access = refresh.access_token
            # ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION: issue a fresh
            # refresh token and invalidate the one that was just used.
            refresh.blacklist()
            new_refresh = RefreshToken.for_user(User.objects.get(pk=user_id))
        except (TokenError, User.DoesNotExist) as exc:
            raise AuthenticationFailed("The refresh token is invalid or expired.") from exc

        response = Response({"detail": "Token refreshed."}, status=status.HTTP_200_OK)
        set_auth_cookies(response, access_token=str(new_access), refresh_token=str(new_refresh))
        get_token(request)
        return response


class LogoutView(EnvelopeMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get("refresh_token")
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                pass  # already invalid/expired — nothing to clean up

        response = Response({"detail": "Logged out."}, status=status.HTTP_200_OK)
        clear_auth_cookies(response)
        return response


class MeView(EnvelopeMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        get_token(request)  # keeps the CSRF cookie fresh on every authenticated page load
        return Response(UserSerializer(request.user).data)


class ChangePasswordView(EnvelopeMixin, APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        # Changing the password invalidates every outstanding session, not
        # just this one — a multi-table write (User + every OutstandingToken
        # row for this user) that must succeed or fail together.
        _blacklist_all_tokens(user)

        response = Response({"detail": "Password changed. Please log in again."})
        clear_auth_cookies(response)
        return response
