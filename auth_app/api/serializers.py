"""Serializers for registration, login and password reset."""

import re

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import (
    validate_password as run_password_validators,
)
from rest_framework import serializers

GENERIC_ERROR = "Please check your inputs and try again."
EMAIL_PATTERN = re.compile(r"^[^\s@]+@(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$")


def normalize_email(value):
    """Trim and lowercase an e-mail address and check its format."""
    email = value.strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise serializers.ValidationError("Please enter a valid email.")
    return email


class RegistrationSerializer(serializers.ModelSerializer):
    """Validate the sign-up data and create an inactive user."""

    confirmed_password = serializers.CharField(write_only=True)

    class Meta:
        """Fields of the registration request and response."""

        model = User
        fields = ["id", "email", "password", "confirmed_password"]
        extra_kwargs = {
            "email": {"required": True},
            "password": {"write_only": True},
        }

    def validate_email(self, value):
        """Reject invalid or already used e-mail addresses."""
        email = normalize_email(value)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(GENERIC_ERROR)
        return email

    def validate_password(self, value):
        """Apply the configured password rules."""
        run_password_validators(value)
        return value

    def validate(self, attrs):
        """Make sure both passwords are equal."""
        if attrs["password"] != attrs["confirmed_password"]:
            raise serializers.ValidationError(
                {"confirmed_password": "Passwords do not match."}
            )
        return attrs

    def create(self, validated_data):
        """Create the user, which stays inactive until activation."""
        email = validated_data["email"]
        user = User.objects.create_user(
            username=email, email=email, password=validated_data["password"]
        )
        user.is_active = False
        user.save(update_fields=["is_active"])
        return user


class LoginSerializer(serializers.Serializer):
    """Check the login data of an active user."""

    email = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        """Return the user or one generic error for every failure."""
        email = attrs["email"].strip().lower()
        user = authenticate(username=email, password=attrs["password"])
        if user is None:
            raise serializers.ValidationError({"detail": GENERIC_ERROR})
        attrs["user"] = user
        return attrs


class PasswordResetSerializer(serializers.Serializer):
    """Validate the e-mail address for a password reset."""

    email = serializers.CharField()

    def validate_email(self, value):
        """Normalize the e-mail address."""
        return normalize_email(value)


class PasswordConfirmSerializer(serializers.Serializer):
    """Validate the new password of a password reset."""

    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        """Apply the configured password rules."""
        run_password_validators(value)
        return value

    def validate(self, attrs):
        """Make sure both passwords are equal."""
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )
        return attrs
