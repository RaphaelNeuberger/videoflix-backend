"""Views for registration, activation, login, logout and password reset."""

from django.contrib.auth.tokens import default_token_generator
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from auth_app.tasks import queue_activation_email, queue_password_reset_email
from auth_app.tokens import account_activation_token
from auth_app.utils import (
    REFRESH_COOKIE_NAME,
    blacklist_refresh_token,
    delete_auth_cookies,
    get_user_by_email,
    get_user_from_uid,
    missing_refresh_response,
    set_access_cookie,
    set_refresh_cookie,
)

from .serializers import (
    LoginSerializer,
    PasswordConfirmSerializer,
    PasswordResetSerializer,
    RegistrationSerializer,
)

LOGOUT_MESSAGE = (
    "Logout successful! All tokens will be deleted. "
    "Refresh token is now invalid."
)


class PublicAPIView(APIView):
    """Base view for endpoints that are open by the API documentation."""

    permission_classes = [AllowAny]
    authentication_classes = []


class RegisterView(PublicAPIView):
    """Create an inactive account and send the activation mail."""

    def post(self, request):
        """Validate the data, store the user and queue the mail."""
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token = queue_activation_email(user)
        data = {"user": {"id": user.pk, "email": user.email}, "token": token}
        return Response(data, status=status.HTTP_201_CREATED)


class ActivateAccountView(PublicAPIView):
    """Activate an account with the link from the activation mail."""

    def get(self, request, uidb64, token):
        """Set the account active if uid and token are valid."""
        user = get_user_from_uid(uidb64)
        if not account_activation_token.check_token(user, token):
            return Response({"message": "Activation failed."},
                            status=status.HTTP_400_BAD_REQUEST)
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response({"message": "Account successfully activated."},
                        status=status.HTTP_200_OK)


class LoginView(PublicAPIView):
    """Log in an active user and set the JWT cookies."""

    def post(self, request):
        """Check the credentials and return the cookies."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        refresh = RefreshToken.for_user(user)
        data = {
            "detail": "Login successful",
            "user": {"id": user.pk, "username": user.username},
        }
        response = Response(data, status=status.HTTP_200_OK)
        set_access_cookie(response, refresh.access_token)
        set_refresh_cookie(response, refresh)
        return response


class LogoutView(PublicAPIView):
    """Blacklist the refresh token and delete both cookies."""

    def post(self, request):
        """Log out the user that owns the refresh cookie."""
        raw_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if raw_token is None:
            return missing_refresh_response()
        blacklist_refresh_token(raw_token)
        response = Response({"detail": LOGOUT_MESSAGE},
                            status=status.HTTP_200_OK)
        delete_auth_cookies(response)
        return response


class TokenRefreshView(PublicAPIView):
    """Issue a new access token from the refresh cookie."""

    def post(self, request):
        """Return a new access token and store it as cookie."""
        raw_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if raw_token is None:
            return missing_refresh_response()
        try:
            access_token = RefreshToken(raw_token).access_token
        except TokenError:
            return Response({"detail": "Invalid refresh token."},
                            status=status.HTTP_401_UNAUTHORIZED)
        data = {"detail": "Token refreshed", "access": str(access_token)}
        response = Response(data, status=status.HTTP_200_OK)
        set_access_cookie(response, access_token)
        return response


class PasswordResetView(PublicAPIView):
    """Send a password reset mail if the address belongs to a user."""

    def post(self, request):
        """Queue the mail and always answer with the same message."""
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_user_by_email(serializer.validated_data["email"])
        if user is not None:
            queue_password_reset_email(user)
        return Response(
            {"detail": "An email has been sent to reset your password."},
            status=status.HTTP_200_OK,
        )


class PasswordConfirmView(PublicAPIView):
    """Set a new password with the link from the reset mail."""

    def post(self, request, uidb64, token):
        """Check the link and store the new password."""
        user = get_user_from_uid(uidb64)
        if not default_token_generator.check_token(user, token):
            return Response({"detail": "Invalid or expired reset link."},
                            status=status.HTTP_400_BAD_REQUEST)
        serializer = PasswordConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response(
            {"detail": "Your Password has been successfully reset."},
            status=status.HTTP_200_OK,
        )
