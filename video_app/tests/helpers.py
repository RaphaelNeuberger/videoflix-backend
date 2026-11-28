"""Shared helpers for the video tests."""

import shutil

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.urls import reverse
from rest_framework.test import APITestCase

from video_app.models import Video
from video_app.utils import get_hls_dir


def create_video(title="Movie Title", category="Drama", is_ready=True):
    """Create a video with a small placeholder file."""
    video = Video(
        title=title,
        description="Movie Description",
        category=category,
        is_ready=is_ready,
    )
    video.video_file.save("movie.mp4", ContentFile(b"video"), save=False)
    video.save()
    return video


def write_hls_file(video, resolution, file_name, content=b"data"):
    """Write a fake HLS file for a video and return its path."""
    folder = get_hls_dir(video.pk, resolution)
    folder.mkdir(parents=True, exist_ok=True)
    file_path = folder / file_name
    file_path.write_bytes(content)
    return file_path


class MediaTestCase(APITestCase):
    """Base class that removes the test media folder after each test."""

    def tearDown(self):
        """Delete all files written during the test."""
        shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)


class LoggedInMediaTestCase(MediaTestCase):
    """Base class with a logged in user and a clean media folder."""

    def setUp(self):
        """Create a user and log in with the cookie flow."""
        User.objects.create_user(
            "user@example.com", "user@example.com", "securepassword"
        )
        self.client.post(reverse("login"), {
            "email": "user@example.com", "password": "securepassword"
        })
