from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import CSRFCheck
from rest_framework_simplejwt.authentication import JWTAuthentication

from .logging_utils import set_user_id

_SAFE_METHODS = ("GET", "HEAD", "OPTIONS", "TRACE")


def _enforce_csrf(request):
    """
    DRF exempts all its views from Django's CsrfViewMiddleware and only
    re-enforces CSRF for SessionAuthentication. Our auth cookie is just as
    ambient (the browser attaches it automatically), so it needs the same
    double-submit check DRF's SessionAuthentication uses — reproduced here
    since JWTAuthentication doesn't provide one.
    """
    check = CSRFCheck(lambda r: None)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    if reason:
        raise exceptions.PermissionDenied(f"CSRF check failed: {reason}")


class CookieJWTAuthentication(JWTAuthentication):
    """
    Reads the access token from the httpOnly auth cookie the browser sends
    automatically. Falls back to a standard `Authorization: Bearer <token>`
    header when present, so the same API is directly usable from curl/Postman
    or any non-browser client without needing cookies at all.
    """

    def authenticate(self, request):
        header = self.get_header(request)
        raw_token = self.get_raw_token(header) if header is not None else None
        from_cookie = False

        if raw_token is None:
            raw_token = request.COOKIES.get(settings.AUTH_COOKIE_ACCESS)
            from_cookie = True

        if raw_token is None:
            return None

        validated_token = self.get_validated_token(raw_token)
        user = self.get_user(validated_token)
        set_user_id(str(user.pk))

        # A Bearer header is set explicitly by the caller, so it carries no
        # ambient-authority risk — only cookie-sourced auth needs the CSRF
        # check, and only for state-changing methods.
        if from_cookie and request.method not in _SAFE_METHODS:
            _enforce_csrf(request)

        return user, validated_token
