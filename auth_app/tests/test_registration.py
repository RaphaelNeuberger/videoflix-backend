"""Tests for registration and account activation."""

from django.contrib.auth.models import User
from django.core import mail
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from auth_app.tokens import account_activation_token
from auth_app.utils import encode_user_id

GENERIC_ERROR = "Please check your inputs and try again."


def registration_payload(**overrides):
    """Return the documented registration body, optionally changed."""
    payload = {
        "email": "user@example.com",
        "password": "securepassword",
        "confirmed_password": "securepassword",
    }
    payload.update(overrides)
    return payload


class RegistrationTests(APITestCase):
    """Tests for POST /api/register/."""

    url = reverse("register")

    def test_register_returns_documented_response(self):
        """A valid request returns 201 with user and token."""
        response = self.client.post(self.url, registration_payload())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertEqual(set(data), {"user", "token"})
        self.assertEqual(set(data["user"]), {"id", "email"})
        self.assertEqual(data["user"]["email"], "user@example.com")
        self.assertIsInstance(data["user"]["id"], int)
        self.assertIsInstance(data["token"], str)

    def test_register_creates_inactive_user(self):
        """The new account stays inactive until it is activated."""
        self.client.post(self.url, registration_payload())
        user = User.objects.get(email="user@example.com")
        self.assertFalse(user.is_active)
        self.assertEqual(user.username, "user@example.com")

    def test_register_sends_activation_mail(self):
        """The activation mail links to the frontend activation page."""
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, registration_payload())
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Confirm your email")
        self.assertEqual(message.to, ["user@example.com"])
        self.assertIn("/pages/auth/activate.html?uid=", message.body)
        html_body = message.alternatives[0].content
        self.assertIn("Activate account", html_body)

    def test_register_normalizes_email(self):
        """Spaces and upper case letters are removed from the address."""
        payload = registration_payload(email="  User@Example.COM ")
        response = self.client.post(self.url, payload)
        self.assertEqual(response.json()["user"]["email"], "user@example.com")

    def test_register_rejects_existing_email_generically(self):
        """A used address returns 400 without naming the reason."""
        User.objects.create_user("user@example.com", "user@example.com")
        payload = registration_payload(email="USER@example.com")
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["email"], [GENERIC_ERROR])

    def test_register_rejects_different_passwords(self):
        """Mismatching passwords return 400."""
        payload = registration_payload(confirmed_password="otherpassword")
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("confirmed_password", response.json())

    def test_register_rejects_short_password(self):
        """Passwords shorter than eight characters return 400."""
        payload = registration_payload(
            password="short", confirmed_password="short"
        )
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_missing_fields(self):
        """An empty body returns 400 for every required field."""
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            set(response.json()), {"email", "password", "confirmed_password"}
        )

    def test_register_rejects_invalid_emails(self):
        """Malformed addresses are rejected."""
        invalid_emails = [
            "test@@test.de", "test @test.de", "test@.de", "test@test..de",
            "test@.test.de", "test@test.d", "test",
        ]
        for email in invalid_emails:
            with self.subTest(email=email):
                payload = registration_payload(email=email)
                response = self.client.post(self.url, payload)
                self.assertEqual(response.status_code, 400)


class ActivationTests(APITestCase):
    """Tests for GET /api/activate/<uidb64>/<token>/."""

    def setUp(self):
        """Create an inactive user with a valid activation link."""
        self.user = User.objects.create_user(
            "user@example.com", "user@example.com", "securepassword",
            is_active=False,
        )
        self.uidb64 = encode_user_id(self.user)
        self.token = account_activation_token.make_token(self.user)

    def activation_url(self, uidb64=None, token=None):
        """Return the activation URL for the given or default values."""
        return reverse("activate", args=[uidb64 or self.uidb64,
                                         token or self.token])

    def test_activation_activates_user(self):
        """A valid link returns 200 and activates the account."""
        response = self.client.get(self.activation_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(), {"message": "Account successfully activated."}
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_activation_link_works_only_once(self):
        """A used link returns 400."""
        self.client.get(self.activation_url())
        response = self.client.get(self.activation_url())
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_activation_rejects_wrong_token(self):
        """A wrong token returns 400 and keeps the account inactive."""
        response = self.client.get(self.activation_url(token="wrong-token"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json(), {"message": "Activation failed."})
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_activation_rejects_unknown_user(self):
        """An uid without user returns 400."""
        response = self.client.get(self.activation_url(uidb64="OTk5"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_activation_rejects_broken_uid(self):
        """An uid that is no base64 value returns 400."""
        response = self.client.get(self.activation_url(uidb64="%%%"))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
