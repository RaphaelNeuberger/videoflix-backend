"""Signal handlers that start the conversion and clean up files."""

import django_rq
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Video
from .tasks import convert_video
from .utils import delete_hls_files, invalidate_video_list_cache


@receiver(post_save, sender=Video)
def handle_video_saved(sender, instance, created, **kwargs):
    """Queue the HLS conversion for new videos and refresh the cache."""
    invalidate_video_list_cache()
    if created:
        transaction.on_commit(
            lambda: django_rq.enqueue(convert_video, instance.pk)
        )


@receiver(post_delete, sender=Video)
def handle_video_deleted(sender, instance, **kwargs):
    """Delete the original, the thumbnail and all HLS files."""
    instance.video_file.delete(save=False)
    instance.thumbnail.delete(save=False)
    delete_hls_files(instance.pk)
    invalidate_video_list_cache()
