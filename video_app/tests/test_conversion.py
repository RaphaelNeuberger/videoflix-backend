"""Tests for the HLS conversion, the signals and the admin."""

import shutil
import subprocess
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.urls import reverse

from video_app.models import Video
from video_app.tasks import convert_video
from video_app.utils import get_hls_dir, get_hls_root

from .helpers import MediaTestCase, create_video, write_hls_file

FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None


def create_sample_file(target):
    """Create a two second test clip with picture and sound."""
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25",
        "-f", "lavfi", "-i", "sine=frequency=440",
        "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", str(target),
    ], check=True, capture_output=True)


class VideoModelTests(MediaTestCase):
    """Tests for the Video model."""

    def test_str_returns_title(self):
        """The admin shows the title of a video."""
        self.assertEqual(str(create_video(title="Big Movie")), "Big Movie")

    def test_new_video_is_not_ready(self):
        """A new upload waits for the conversion."""
        video = Video.objects.create(title="T", description="D",
                                     category="C", video_file="x.mp4")
        self.assertFalse(video.is_ready)


class ConversionSignalTests(MediaTestCase):
    """Tests for the signals that queue jobs and clean up files."""

    @mock.patch("video_app.signals.django_rq.enqueue")
    def test_new_video_queues_conversion(self, enqueue):
        """Saving a new video queues the conversion after the commit."""
        with self.captureOnCommitCallbacks(execute=True):
            video = create_video(is_ready=False)
        enqueue.assert_called_once_with(convert_video, video.pk)

    @mock.patch("video_app.signals.django_rq.enqueue")
    def test_updated_video_is_not_converted_again(self, enqueue):
        """Changing the title does not start a new conversion."""
        video = create_video()
        with self.captureOnCommitCallbacks(execute=True):
            video.title = "New title"
            video.save()
        enqueue.assert_not_called()

    def test_delete_removes_all_files(self):
        """Deleting a video removes original, thumbnail and HLS files."""
        video = create_video()
        video.thumbnail.save("1.jpg", ContentFile(b"jpg"))
        write_hls_file(video, "480p", "000.ts")
        paths = [Path(video.video_file.path), Path(video.thumbnail.path)]
        hls_root = get_hls_root(video.pk)
        video.delete()
        for path in paths:
            self.assertFalse(path.exists())
        self.assertFalse(hls_root.exists())


class ConversionTaskTests(MediaTestCase):
    """Tests for the background job that runs ffmpeg."""

    @mock.patch("video_app.tasks.subprocess.run")
    def test_convert_runs_ffmpeg_for_every_resolution(self, run):
        """One ffmpeg call per resolution plus one for the thumbnail."""
        video = create_video(is_ready=False)
        convert_video(video.pk)
        self.assertEqual(run.call_count, len(settings.VIDEO_RESOLUTIONS) + 1)
        video.refresh_from_db()
        self.assertTrue(video.is_ready)
        self.assertEqual(video.thumbnail.name, f"thumbnails/{video.pk}.jpg")

    @mock.patch("video_app.tasks.subprocess.run")
    def test_convert_keeps_uploaded_thumbnail(self, run):
        """An uploaded thumbnail is not replaced by a frame."""
        video = create_video(is_ready=False)
        video.thumbnail.save("own.jpg", ContentFile(b"jpg"))
        convert_video(video.pk)
        self.assertEqual(run.call_count, len(settings.VIDEO_RESOLUTIONS))
        video.refresh_from_db()
        self.assertEqual(video.thumbnail.name, "thumbnails/own.jpg")

    @mock.patch("video_app.tasks.subprocess.run")
    def test_failed_conversion_keeps_video_hidden(self, run):
        """If ffmpeg fails the video is not marked as ready."""
        run.side_effect = subprocess.CalledProcessError(1, "ffmpeg")
        video = create_video(is_ready=False)
        with self.assertRaises(subprocess.CalledProcessError):
            convert_video(video.pk)
        video.refresh_from_db()
        self.assertFalse(video.is_ready)

    @skipUnless(FFMPEG_AVAILABLE, "ffmpeg is not installed")
    def test_real_conversion_creates_playlists_and_segments(self):
        """ffmpeg creates a playlist and segments for each resolution."""
        settings.MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
        sample = settings.MEDIA_ROOT / "sample.mp4"
        create_sample_file(sample)
        video = create_video(is_ready=False)
        video.video_file.name = "sample.mp4"
        video.save()
        convert_video(video.pk)
        for resolution in settings.VIDEO_RESOLUTIONS:
            with self.subTest(resolution=resolution):
                folder = get_hls_dir(video.pk, resolution)
                self.assertTrue((folder / "index.m3u8").is_file())
                self.assertTrue((folder / "000.ts").is_file())


class VideoAdminTests(MediaTestCase):
    """Tests for the admin pages of the videos."""

    def setUp(self):
        """Log in as superuser."""
        User.objects.create_superuser("admin", "admin@example.com", "pw")
        self.client.login(username="admin", password="pw")

    def test_admin_list_is_usable(self):
        """The video list in the admin loads."""
        create_video()
        response = self.client.get(reverse("admin:video_app_video_changelist"))
        self.assertEqual(response.status_code, 200)

    def test_admin_add_page_is_usable(self):
        """The upload form in the admin loads."""
        response = self.client.get(reverse("admin:video_app_video_add"))
        self.assertEqual(response.status_code, 200)
