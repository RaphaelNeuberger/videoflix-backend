"""Central URL configuration of the Videoflix backend."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("django-rq/", include("django_rq.urls")),
    path("api/", include("auth_app.api.urls")),
    path("api/", include("video_app.api.urls")),
    re_path(
        r"^media/thumbnails/(?P<path>.+)$",
        serve,
        {"document_root": settings.MEDIA_ROOT / "thumbnails"},
    ),
]
