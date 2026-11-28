"""Database models of the video app."""

from django.db import models


class Video(models.Model):
    """A movie that is converted to HLS and streamed to the frontend."""

    created_at = models.DateTimeField(auto_now_add=True)
    title = models.CharField(max_length=120)
    description = models.TextField()
    category = models.CharField(max_length=60)
    video_file = models.FileField(upload_to="videos/originals/")
    thumbnail = models.ImageField(upload_to="thumbnails/", blank=True)
    is_ready = models.BooleanField(
        default=False,
        help_text="Set automatically after the HLS conversion finished.",
    )

    class Meta:
        """Order, names and default sorting for the admin."""

        ordering = ["-created_at"]
        verbose_name = "Video"
        verbose_name_plural = "Videos"

    def __str__(self):
        """Return the title for the admin and the shell."""
        return self.title
