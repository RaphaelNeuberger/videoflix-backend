"""App configuration of the video app."""

from django.apps import AppConfig


class VideoAppConfig(AppConfig):
    """Configuration for videos, HLS conversion and streaming."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "video_app"

    def ready(self):
        """Connect the signal handlers of this app."""
        from . import signals  # noqa: F401
