"""Views for the video list and HLS streaming."""

from django.core.cache import cache
from django.http import FileResponse
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from video_app.models import Video
from video_app.utils import (
    MANIFEST_NAME,
    VIDEO_LIST_TIMEOUT,
    get_hls_file,
    get_segment_file,
    get_video_list_cache_key,
)

from .serializers import VideoListSerializer


class VideoListView(ListAPIView):
    """List all converted videos, newest first, cached in Redis."""

    permission_classes = [IsAuthenticated]
    serializer_class = VideoListSerializer
    queryset = Video.objects.filter(is_ready=True).order_by("-created_at")

    def list(self, request, *args, **kwargs):
        """Return the cached list or build and cache it."""
        cache_key = get_video_list_cache_key(request)
        data = cache.get(cache_key)
        if data is None:
            serializer = self.get_serializer(self.get_queryset(), many=True)
            data = serializer.data
            cache.set(cache_key, data, VIDEO_LIST_TIMEOUT)
        return Response(data)


class HLSManifestView(APIView):
    """Deliver the HLS playlist of a video in one resolution."""

    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution):
        """Return the index.m3u8 file."""
        file_path = get_hls_file(movie_id, resolution, MANIFEST_NAME)
        return FileResponse(
            open(file_path, "rb"),
            content_type="application/vnd.apple.mpegurl",
        )


class HLSSegmentView(APIView):
    """Deliver one HLS video segment of a video."""

    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution, segment):
        """Return the binary .ts segment."""
        file_path = get_segment_file(movie_id, resolution, segment)
        return FileResponse(open(file_path, "rb"), content_type="video/MP2T")
