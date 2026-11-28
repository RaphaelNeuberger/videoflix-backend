"""URL routes of the video API."""

from django.urls import path

from .views import HLSManifestView, HLSSegmentView, VideoListView

urlpatterns = [
    path("video/", VideoListView.as_view(), name="video_list"),
    path(
        "video/<int:movie_id>/<str:resolution>/index.m3u8",
        HLSManifestView.as_view(),
        name="video_manifest",
    ),
    path(
        "video/<int:movie_id>/<str:resolution>/<str:segment>/",
        HLSSegmentView.as_view(),
        name="video_segment",
    ),
    path(
        "video/<int:movie_id>/<str:resolution>/<str:segment>",
        HLSSegmentView.as_view(),
        name="video_segment_plain",
    ),
]
