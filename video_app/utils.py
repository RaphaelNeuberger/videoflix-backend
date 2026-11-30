"""Helper functions for HLS paths, ffmpeg commands and caching."""

import re
import shutil
import time

from django.conf import settings
from django.core.cache import cache
from django.http import Http404

from .models import Video

SEGMENT_PATTERN = re.compile(r"^\d{3,}\.ts$")
MANIFEST_NAME = "index.m3u8"
VIDEO_LIST_VERSION_KEY = "video_list_version"
VIDEO_LIST_TIMEOUT = 60 * 15


def get_hls_root(video_id):
    """Return the folder that holds all HLS files of a video."""
    return settings.MEDIA_ROOT / "hls" / str(video_id)


def get_hls_dir(video_id, resolution):
    """Return the folder of one resolution of a video."""
    return get_hls_root(video_id) / resolution


def get_hls_file(video_id, resolution, file_name):
    """Return the path of an existing HLS file or raise 404."""
    if resolution not in settings.VIDEO_RESOLUTIONS:
        raise Http404("Unknown resolution.")
    if not Video.objects.filter(pk=video_id, is_ready=True).exists():
        raise Http404("Video not found.")
    file_path = get_hls_dir(video_id, resolution) / file_name
    if not file_path.is_file():
        raise Http404("File not found.")
    return file_path


def get_segment_file(video_id, resolution, segment):
    """Return the path of a valid segment name or raise 404."""
    if not SEGMENT_PATTERN.match(segment):
        raise Http404("Invalid segment name.")
    return get_hls_file(video_id, resolution, segment)


def build_hls_command(source, target_dir, height):
    """Return the ffmpeg command that creates one HLS rendition."""
    return [
        "ffmpeg", "-y", "-i", str(source),
        "-vf", f"scale=-2:{height}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-ac", "2",
        "-hls_time", str(settings.HLS_SEGMENT_SECONDS),
        "-hls_playlist_type", "vod",
        "-hls_segment_filename", str(target_dir / "%03d.ts"),
        str(target_dir / MANIFEST_NAME),
    ]


def build_thumbnail_command(source, target):
    """Return the ffmpeg command that grabs one frame as thumbnail."""
    return [
        "ffmpeg", "-y", "-ss", "1", "-i", str(source),
        "-frames:v", "1", "-vf", "scale=-2:720", str(target),
    ]


def delete_hls_files(video_id):
    """Remove all converted files of a video."""
    shutil.rmtree(get_hls_root(video_id), ignore_errors=True)


def get_video_list_cache_key(request):
    """Return the cache key of the video list for the current host."""
    version = cache.get(VIDEO_LIST_VERSION_KEY, 0)
    return f"video_list:{version}:{request.get_host()}"


def invalidate_video_list_cache():
    """Make every cached video list outdated."""
    cache.set(VIDEO_LIST_VERSION_KEY, time.time_ns(), None)
