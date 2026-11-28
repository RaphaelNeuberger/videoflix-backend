"""Background jobs that convert uploaded videos to HLS."""

import subprocess

from django.conf import settings

from .models import Video
from .utils import build_hls_command, build_thumbnail_command, get_hls_dir


def run_ffmpeg(command):
    """Run an ffmpeg command and raise an error if it fails."""
    subprocess.run(command, check=True, capture_output=True)


def convert_resolution(video, resolution, height):
    """Create the HLS playlist and segments for one resolution."""
    target_dir = get_hls_dir(video.pk, resolution)
    target_dir.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(build_hls_command(video.video_file.path, target_dir, height))


def create_thumbnail(video):
    """Grab a frame as thumbnail if no thumbnail was uploaded."""
    if video.thumbnail:
        return
    relative_path = f"thumbnails/{video.pk}.jpg"
    target = settings.MEDIA_ROOT / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(build_thumbnail_command(video.video_file.path, target))
    video.thumbnail.name = relative_path


def convert_video(video_id):
    """Convert a video to all resolutions and mark it as ready."""
    video = Video.objects.get(pk=video_id)
    for resolution, height in settings.VIDEO_RESOLUTIONS.items():
        convert_resolution(video, resolution, height)
    create_thumbnail(video)
    video.is_ready = True
    video.save(update_fields=["thumbnail", "is_ready"])
