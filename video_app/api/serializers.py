"""Serializers of the video API."""

from rest_framework import serializers

from video_app.models import Video


class VideoListSerializer(serializers.ModelSerializer):
    """Return the metadata of a video for the dashboard."""

    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        """Fields in the order of the API documentation."""

        model = Video
        fields = [
            "id",
            "created_at",
            "title",
            "description",
            "thumbnail_url",
            "category",
        ]

    def get_thumbnail_url(self, video):
        """Return the absolute thumbnail URL or an empty string."""
        if not video.thumbnail:
            return ""
        return self.context["request"].build_absolute_uri(video.thumbnail.url)
