"""Authentication class that reads the JWT from an HttpOnly cookie."""

from rest_framework_simplejwt.authentication import JWTAuthentication

ACCESS_COOKIE_NAME = "access_token"


class CookieJWTAuthentication(JWTAuthentication):
    """Authenticate requests with the access token stored in a cookie."""

    def authenticate(self, request):
        """Return the user and token from the access cookie, if present."""
        raw_token = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if raw_token is None:
            return None
        validated_token = self.get_validated_token(raw_token)
        return self.get_user(validated_token), validated_token
