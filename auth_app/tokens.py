"""Token generators for account activation links."""

from django.contrib.auth.tokens import PasswordResetTokenGenerator


class AccountActivationTokenGenerator(PasswordResetTokenGenerator):
    """Create activation tokens that expire once the account is active."""

    def _make_hash_value(self, user, timestamp):
        """Include the active flag so a used link becomes invalid."""
        return f"{user.pk}{timestamp}{user.is_active}"


account_activation_token = AccountActivationTokenGenerator()
