"""Admin configuration for uploading and managing videos."""

from django.contrib import admin

from .models import Video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    """Upload videos; conversion and thumbnail run in the background."""

    list_display = ["title", "category", "created_at", "is_ready"]
    list_filter = ["category", "is_ready"]
    search_fields = ["title", "description"]
    readonly_fields = ["created_at", "is_ready"]
