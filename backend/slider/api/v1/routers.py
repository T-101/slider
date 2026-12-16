from django.conf import settings
from rest_framework.routers import DefaultRouter, SimpleRouter

from slider.api.v1.viewsets import PictureViewSet, PictureVisibilityViewSet, UploadToggleViewSet

router = DefaultRouter() if settings.DEBUG else SimpleRouter()

router.register('picture', PictureViewSet, basename="picture")
router.register('set_upload', UploadToggleViewSet, basename="set_upload")
router.register('picture_visibility', PictureVisibilityViewSet, basename="picture_visibility")
