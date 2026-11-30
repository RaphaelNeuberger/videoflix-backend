"""Tests for login, logout, token refresh and cookie authentication."""

from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from auth_app.api.serializers import INACTIVE_ERROR

GENERIC_ERROR = "Please check your inputs and try again."
LOGIN_BODY = {"email": "user@example.com", "password": "securepassword"}


def create_active_user():
    """Create the active user that matches LOGIN_BODY."""
    return User.objects.create_user(
        "user@example.com", "user@example.com", "securepassword"
    )


class LoginTests(APITestCase):
    """Tests for POST /api/login/."""

    url = reverse("login")

    def setUp(self):
        """Create an active user."""
        self.user = create_active_user()

    def test_login_returns_documented_response(self):
        """Valid credentials return 200 with detail and user."""
        response = self.client.post(self.url, LOGIN_BODY)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {
            "detail": "Login successful",
            "user": {"id": self.user.pk, "username": "user@example.com"},
        })

    def test_login_sets_httponly_cookies(self):
        """Access and refresh token are stored as HttpOnly cookies."""
        response = self.client.post(self.url, LOGIN_BODY)
        for name in ["access_token", "refresh_token"]:
            with self.subTest(cookie=name):
                cookie = response.cookies[name]
                self.assertTrue(cookie.value)
                self.assertTrue(cookie["httponly"])
                self.assertEqual(cookie["samesite"], "Lax")

    def test_login_does_not_return_tokens_in_body(self):
        """The frontend never receives the JWT in the response body."""
        response = self.client.post(self.url, LOGIN_BODY)
        body = response.content.decode()
        self.assertNotIn(response.cookies["access_token"].value, body)

    def test_login_accepts_upper_case_email(self):
        """The address is compared without case."""
        body = {**LOGIN_BODY, "email": " USER@example.com "}
        response = self.client.post(self.url, body)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_rejects_wrong_password_generically(self):
        """A wrong password returns 400 with the generic message."""
        body = {**LOGIN_BODY, "password": "wrongpassword"}
        response = self.client.post(self.url, body)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json(), {"detail": [GENERIC_ERROR]})

    def test_login_rejects_unknown_email_generically(self):
        """An unknown address gets the same message as a wrong password."""
        body = {**LOGIN_BODY, "email": "nobody@example.com"}
        response = self.client.post(self.url, body)
        self.assertEqual(response.json(), {"detail": [GENERIC_ERROR]})

    def test_login_rejects_inactive_user(self):
        """An account that is not activated cannot log in."""
        self.user.is_active = False
        self.user.save()
        response = self.client.post(self.url, LOGIN_BODY)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("access_token", response.cookies)

    def test_inactive_user_is_told_to_activate(self):
        """The right password of an inactive account names the reason."""
        self.user.is_active = False
        self.user.save()
        response = self.client.post(self.url, LOGIN_BODY)
        self.assertEqual(response.json(), {"detail": [INACTIVE_ERROR]})

    def test_inactive_user_with_wrong_password_gets_generic_error(self):
        """A wrong password never reveals that the account exists."""
        self.user.is_active = False
        self.user.save()
        body = {**LOGIN_BODY, "password": "wrongpassword"}
        response = self.client.post(self.url, body)
        self.assertEqual(response.json(), {"detail": [GENERIC_ERROR]})

    def test_login_rejects_missing_fields(self):
        """An empty body returns 400."""
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class LoggedInTestCase(APITestCase):
    """Base class that logs in a user and keeps the cookies."""

    def setUp(self):
        """Create a user and log in."""
        self.user = create_active_user()
        self.client.post(reverse("login"), LOGIN_BODY)
        self.refresh_token = self.client.cookies["refresh_token"].value


class LogoutTests(LoggedInTestCase):
    """Tests for POST /api/logout/."""

    url = reverse("logout")

    def test_logout_returns_documented_response(self):
        """Logout returns 200 with the documented message."""
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {
            "detail": "Logout successful! All tokens will be deleted. "
                      "Refresh token is now invalid."
        })

    def test_logout_deletes_cookies(self):
        """Both cookies are removed from the browser."""
        response = self.client.post(self.url)
        for name in ["access_token", "refresh_token"]:
            with self.subTest(cookie=name):
                self.assertEqual(response.cookies[name].value, "")
                self.assertEqual(response.cookies[name]["max-age"], 0)

    def test_logout_blacklists_refresh_token(self):
        """The old refresh token cannot be used after logout."""
        self.client.post(self.url)
        self.client.cookies["refresh_token"] = self.refresh_token
        response = self.client.post(reverse("token_refresh"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_without_cookie_returns_400(self):
        """A request without refresh cookie returns 400."""
        self.client.cookies.clear()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_with_invalid_cookie_still_deletes_cookies(self):
        """An invalid refresh token is unusable, the cookies are removed."""
        self.client.cookies["refresh_token"] = "invalid"
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.cookies["refresh_token"].value, "")


class TokenRefreshTests(LoggedInTestCase):
    """Tests for POST /api/token/refresh/."""

    url = reverse("token_refresh")

    def test_refresh_returns_documented_response(self):
        """A valid refresh cookie returns 200 with a new access token."""
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(set(data), {"detail", "access"})
        self.assertEqual(data["detail"], "Token refreshed")

    def test_refresh_sets_new_access_cookie(self):
        """The new access token is stored as HttpOnly cookie."""
        response = self.client.post(self.url)
        cookie = response.cookies["access_token"]
        self.assertEqual(cookie.value, response.json()["access"])
        self.assertTrue(cookie["httponly"])

    def test_refresh_without_cookie_returns_400(self):
        """A missing refresh cookie returns 400."""
        self.client.cookies.clear()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_refresh_with_invalid_cookie_returns_401(self):
        """An invalid refresh cookie returns 401."""
        self.client.cookies["refresh_token"] = "invalid"
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class CookieAuthenticationTests(LoggedInTestCase):
    """Tests for the authentication with the access cookie."""

    url = reverse("video_list")

    def test_access_cookie_authenticates_request(self):
        """A protected endpoint accepts the access cookie."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_missing_cookie_returns_401(self):
        """Without cookie a protected endpoint returns 401."""
        self.client.cookies.clear()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_invalid_cookie_returns_401(self):
        """A manipulated access cookie returns 401."""
        self.client.cookies["access_token"] = "invalid"
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_authorization_header_is_ignored(self):
        """The token is only accepted as cookie, never as header."""
        self.client.cookies.clear()
        token = RefreshToken.for_user(self.user).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
