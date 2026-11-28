"""Helper functions for cookies, activation and password reset links."""

from contextlib import suppress

from django.conf import settings
from django.contrib.auth.models import User
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .authentication import ACCESS_COOKIE_NAME

REFRESH_COOKIE_NAME = "refresh_token"


def encode_user_id(user):
    """Return the base64 encoded primary key of the user."""
    return urlsafe_base64_encode(force_bytes(user.pk))


def get_user_from_uid(uidb64):
    """Return the user for a base64 encoded id or None."""
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        return User.objects.get(pk=user_id)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None


def build_frontend_link(page, uidb64, token):
    """Return the frontend link that carries the uid and the token."""
    base_url = f"{settings.FRONTEND_URL}/pages/auth/{page}"
    return f"{base_url}?uid={uidb64}&token={token}"


def set_auth_cookie(response, name, value, lifetime):
    """Store a token as HttpOnly cookie on the response."""
    response.set_cookie(
        key=name,
        value=str(value),
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def set_access_cookie(response, access_token):
    """Store the access token as HttpOnly cookie."""
    lifetime = settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]
    set_auth_cookie(response, ACCESS_COOKIE_NAME, access_token, lifetime)


def set_refresh_cookie(response, refresh_token):
    """Store the refresh token as HttpOnly cookie."""
    lifetime = settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]
    set_auth_cookie(response, REFRESH_COOKIE_NAME, refresh_token, lifetime)


def delete_auth_cookies(response):
    """Remove both token cookies from the browser."""
    samesite = settings.AUTH_COOKIE_SAMESITE
    response.delete_cookie(ACCESS_COOKIE_NAME, samesite=samesite)
    response.delete_cookie(REFRESH_COOKIE_NAME, samesite=samesite)


def get_user_by_email(email):
    """Return the user with this e-mail address or None."""
    return User.objects.filter(email__iexact=email).first()


def blacklist_refresh_token(raw_token):
    """Blacklist a refresh token; an invalid token is already unusable."""
    with suppress(TokenError):
        RefreshToken(raw_token).blacklist()


def missing_refresh_response():
    """Return the 400 response for a request without refresh cookie."""
    return Response({"detail": "Refresh token is missing."},
                    status=status.HTTP_400_BAD_REQUEST)
