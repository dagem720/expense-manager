from django.contrib.auth import get_user_model, password_validation
from django.db import transaction
from rest_framework import serializers

from .models import EmailOTP
from .otp import verify_otp

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "date_joined")
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    # Declared explicitly so DRF doesn't auto-attach a UniqueValidator from
    # the model's unique=True — that would reject retries against an
    # inactive (never-verified) row too. validate_email below implements
    # the real "only an *active* account blocks registration" rule instead.
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True, required=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ("email", "password", "first_name", "last_name")

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email=value, is_active=True).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated_data):
        password = validated_data.pop("password")
        email = validated_data.pop("email")
        # An inactive row for this email means someone abandoned
        # verification last time — reuse it instead of blocking them.
        user, _ = User.objects.update_or_create(
            email=email,
            defaults={**validated_data, "is_active": False},
        )
        user.set_password(password)
        user.save(update_fields=["password"])
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True, write_only=True, style={"input_type": "password"})


class VerifyEmailSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    code = serializers.CharField(required=True, min_length=6, max_length=6)

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"].strip().lower(), is_active=False).first()
        if user is None or not verify_otp(user, EmailOTP.PURPOSE_VERIFY_EMAIL, attrs["code"]):
            raise serializers.ValidationError({"code": ["Invalid or expired code."]})
        attrs["user"] = user
        return attrs


class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)


class ForgotPasswordSerializer(serializers.Serializer):
    """Deliberately reveals whether the email has an account (a product
    choice made in favor of clearer UX over anti-enumeration hardening —
    see accounts/views.py:ForgotPasswordView for the tradeoff)."""

    email = serializers.EmailField(required=True)

    def validate_email(self, value):
        value = value.strip().lower()
        if not User.objects.filter(email=value, is_active=True).exists():
            raise serializers.ValidationError("No account found with that email.")
        return value


class VerifyResetCodeSerializer(serializers.Serializer):
    """A non-consuming pre-check: confirms the code is valid so the frontend
    can move on to the new-password step, without burning the code the way
    ResetPasswordSerializer's real verify_otp call does."""

    email = serializers.EmailField(required=True)
    code = serializers.CharField(required=True, min_length=6, max_length=6)

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"].strip().lower(), is_active=True).first()
        if user is None or not verify_otp(user, EmailOTP.PURPOSE_PASSWORD_RESET, attrs["code"], consume=False):
            raise serializers.ValidationError({"code": ["Invalid or expired code."]})
        return attrs


class ResetPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    code = serializers.CharField(required=True, min_length=6, max_length=6)
    new_password = serializers.CharField(required=True, write_only=True)

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"].strip().lower(), is_active=True).first()
        if user is None or not verify_otp(user, EmailOTP.PURPOSE_PASSWORD_RESET, attrs["code"]):
            raise serializers.ValidationError({"code": ["Invalid or expired code."]})
        password_validation.validate_password(attrs["new_password"], user=user)
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(required=True, write_only=True)
    new_password = serializers.CharField(required=True, write_only=True)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, user=self.context["request"].user)
        return value
