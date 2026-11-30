"""Tests for the video list and the HLS streaming endpoints."""

from datetime import timedelta

from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from video_app.models import Video

from .helpers import LoggedInMediaTestCase, create_video, write_hls_file

DOC_FIELDS = [
    "id", "created_at", "title", "description", "thumbnail_url", "category",
]


class VideoListTests(LoggedInMediaTestCase):
    """Tests for GET /api/video/."""

    url = reverse("video_list")

    def test_list_returns_documented_fields(self):
        """Every entry has exactly the documented fields and types."""
        create_video()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        entry = response.json()[0]
        self.assertEqual(list(entry), DOC_FIELDS)
        self.assertIsInstance(entry["id"], int)
        self.assertEqual(entry["title"], "Movie Title")
        self.assertEqual(entry["category"], "Drama")

    def test_list_returns_utc_timestamps(self):
        """created_at ends with Z like in the API documentation."""
        create_video()
        entry = self.client.get(self.url).json()[0]
        self.assertTrue(entry["created_at"].endswith("Z"))

    def test_list_returns_absolute_thumbnail_url(self):
        """The thumbnail URL contains host and media path."""
        video = create_video()
        video.thumbnail.save("1.jpg", ContentFile(b"jpg"))
        entry = self.client.get(self.url).json()[0]
        self.assertEqual(
            entry["thumbnail_url"],
            "http://testserver/media/thumbnails/1.jpg",
        )

    def test_list_returns_empty_string_without_thumbnail(self):
        """A missing thumbnail is an empty string, never null."""
        create_video()
        entry = self.client.get(self.url).json()[0]
        self.assertEqual(entry["thumbnail_url"], "")

    def test_list_is_ordered_newest_first(self):
        """Videos are sorted by creation date descending."""
        older = create_video(title="Older")
        Video.objects.filter(pk=older.pk).update(
            created_at=timezone.now() - timedelta(days=3)
        )
        create_video(title="Newer")
        titles = [entry["title"] for entry in self.client.get(self.url).json()]
        self.assertEqual(titles, ["Newer", "Older"])

    def test_list_hides_videos_in_conversion(self):
        """Videos without finished HLS conversion are not listed."""
        create_video(is_ready=False)
        self.assertEqual(self.client.get(self.url).json(), [])

    def test_list_cache_is_refreshed_after_upload(self):
        """A new video appears although the list was cached before."""
        create_video(title="First")
        self.client.get(self.url)
        create_video(title="Second")
        self.assertEqual(len(self.client.get(self.url).json()), 2)

    def test_list_cache_is_refreshed_after_delete(self):
        """A deleted video disappears from the cached list."""
        video = create_video()
        self.client.get(self.url)
        video.delete()
        self.assertEqual(self.client.get(self.url).json(), [])

    def test_list_requires_authentication(self):
        """Anonymous requests return 401."""
        self.client.cookies.clear()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class ManifestTests(LoggedInMediaTestCase):
    """Tests for GET /api/video/<movie_id>/<resolution>/index.m3u8."""

    def setUp(self):
        """Log in and create a video with a playlist in 720p."""
        super().setUp()
        self.video = create_video()
        write_hls_file(self.video, "720p", "index.m3u8", b"#EXTM3U")

    def manifest_url(self, movie_id=None, resolution="720p"):
        """Return the playlist URL of a video and resolution."""
        return reverse("video_manifest",
                       args=[movie_id or self.video.pk, resolution])

    def test_manifest_returns_playlist(self):
        """The playlist is returned with the HLS content type."""
        response = self.client.get(self.manifest_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"],
                         "application/vnd.apple.mpegurl")
        self.assertEqual(b"".join(response.streaming_content), b"#EXTM3U")

    def test_manifest_for_unknown_video_returns_404(self):
        """An unknown movie id returns 404."""
        response = self.client.get(self.manifest_url(movie_id=999))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_manifest_for_unknown_resolution_returns_404(self):
        """A resolution that is not offered returns 404."""
        response = self.client.get(self.manifest_url(resolution="360p"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_manifest_not_converted_returns_404(self):
        """A resolution without playlist returns 404."""
        response = self.client.get(self.manifest_url(resolution="1080p"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_manifest_of_video_in_conversion_returns_404(self):
        """A video that is still converted cannot be streamed yet."""
        self.video.is_ready = False
        self.video.save()
        response = self.client.get(self.manifest_url())
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_manifest_requires_authentication(self):
        """Anonymous requests return 401."""
        self.client.cookies.clear()
        response = self.client.get(self.manifest_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class SegmentTests(LoggedInMediaTestCase):
    """Tests for GET /api/video/<movie_id>/<resolution>/<segment>/."""

    def setUp(self):
        """Log in and create a video with one segment in 480p."""
        super().setUp()
        self.video = create_video()
        write_hls_file(self.video, "480p", "000.ts", b"segment")

    def segment_url(self, segment="000.ts", name="video_segment"):
        """Return the URL of a segment of the test video."""
        return reverse(name, args=[self.video.pk, "480p", segment])

    def test_segment_returns_binary_data(self):
        """The segment is returned with the MPEG-TS content type."""
        response = self.client.get(self.segment_url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "video/MP2T")
        self.assertEqual(b"".join(response.streaming_content), b"segment")

    def test_segment_without_trailing_slash(self):
        """hls.js requests segments without slash, which also works."""
        response = self.client.get(
            self.segment_url(name="video_segment_plain")
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_missing_segment_returns_404(self):
        """A segment that does not exist returns 404."""
        response = self.client.get(self.segment_url("999.ts"))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invalid_segment_name_returns_404(self):
        """Names that are no segment files are rejected."""
        for segment in ["index.m3u8", "..", "000.mp4", "secret.ts"]:
            with self.subTest(segment=segment):
                response = self.client.get(self.segment_url(segment))
                self.assertEqual(response.status_code, 404)

    def test_segment_of_video_in_conversion_returns_404(self):
        """Segments of a video in conversion are not delivered."""
        self.video.is_ready = False
        self.video.save()
        response = self.client.get(self.segment_url())
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_segment_requires_authentication(self):
        """Anonymous requests return 401."""
        self.client.cookies.clear()
        response = self.client.get(self.segment_url())
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class ThumbnailMediaTests(LoggedInMediaTestCase):
    """Tests for the public thumbnail route."""

    def test_thumbnail_is_served_publicly(self):
        """Thumbnails can be loaded by an img tag without cookies."""
        video = create_video()
        video.thumbnail.save("1.jpg", ContentFile(b"jpg"))
        self.client.cookies.clear()
        response = self.client.get("/media/thumbnails/1.jpg")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_original_video_is_not_public(self):
        """Uploaded originals are not reachable through a media URL."""
        create_video()
        response = self.client.get("/media/videos/originals/movie.mp4")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
