"""Tests for the password reset and the password confirmation."""

from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from auth_app.utils import encode_user_id

RESET_MESSAGE = "An email has been sent to reset your password."


class PasswordResetTests(APITestCase):
    """Tests for POST /api/password_reset/."""

    url = reverse("password_reset")

    def setUp(self):
        """Create an active user."""
        User.objects.create_user(
            "user@example.com", "user@example.com", "securepassword"
        )

    def test_reset_returns_documented_response(self):
        """A known address returns 200 with the documented message."""
        response = self.client.post(self.url, {"email": "user@example.com"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"detail": RESET_MESSAGE})

    def test_reset_sends_mail_with_frontend_link(self):
        """The mail links to the frontend page for the new password."""
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, {"email": "USER@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Reset your Password")
        self.assertIn("/pages/auth/confirm_password.html?uid=", message.body)
        self.assertIn("Reset password", message.alternatives[0].content)

    def test_reset_for_unknown_email_reveals_nothing(self):
        """An unknown address gets the same answer but no mail."""
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {"email": "no@example.com"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"detail": RESET_MESSAGE})
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_rejects_invalid_email(self):
        """A malformed address returns 400."""
        response = self.client.post(self.url, {"email": "test@@test.de"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class PasswordConfirmTests(APITestCase):
    """Tests for POST /api/password_confirm/<uidb64>/<token>/."""

    body = {
        "new_password": "newsecurepassword",
        "confirm_password": "newsecurepassword",
    }

    def setUp(self):
        """Create a user and a valid reset link."""
        self.user = User.objects.create_user(
            "user@example.com", "user@example.com", "securepassword"
        )
        self.uidb64 = encode_user_id(self.user)
        self.token = default_token_generator.make_token(self.user)

    def confirm_url(self, token=None):
        """Return the confirmation URL with the given or default token."""
        return reverse("password_confirm",
                       args=[self.uidb64, token or self.token])

    def test_confirm_returns_documented_response(self):
        """A valid link returns 200 with the documented message."""
        response = self.client.post(self.confirm_url(), self.body)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {
            "detail": "Your Password has been successfully reset."
        })

    def test_confirm_replaces_password(self):
        """The new password works and the old one does not."""
        self.client.post(self.confirm_url(), self.body)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("newsecurepassword"))
        self.assertFalse(self.user.check_password("securepassword"))

    def test_confirm_allows_login_with_new_password(self):
        """After the reset the user can log in with the new password."""
        self.client.post(self.confirm_url(), self.body)
        response = self.client.post(reverse("login"), {
            "email": "user@example.com", "password": "newsecurepassword"
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_confirm_link_works_only_once(self):
        """The link is invalid after the password was changed."""
        self.client.post(self.confirm_url(), self.body)
        response = self.client.post(self.confirm_url(), self.body)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_confirm_rejects_wrong_token(self):
        """A wrong token returns 400."""
        response = self.client.post(self.confirm_url("wrong"), self.body)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_confirm_rejects_different_passwords(self):
        """Mismatching passwords return 400 and keep the old password."""
        body = {**self.body, "confirm_password": "otherpassword"}
        response = self.client.post(self.confirm_url(), body)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("securepassword"))

    def test_confirm_rejects_short_password(self):
        """A password with less than eight characters returns 400."""
        body = {"new_password": "short", "confirm_password": "short"}
        response = self.client.post(self.confirm_url(), body)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
