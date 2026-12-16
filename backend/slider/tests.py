from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from slider.models import Picture, Settings


class PictureUploadSwitchTests(APITestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        self.configuration = Settings.load()
        media_root = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media_root))
        user = get_user_model().objects.create_user(username="moderator", is_staff=True)
        self.client.force_authenticate(user)
        self.pictures_url = reverse("picture-list")

    def upload(self, name="picture.webp"):
        with BytesIO() as data:
            Image.new("RGB", (1, 1)).save(data, format="WEBP")
            return SimpleUploadedFile(name, data.getvalue(), content_type="image/webp")

    def test_create_uses_current_setting_even_when_cache_is_stale(self):
        Settings.objects.filter(pk=self.configuration.pk).update(uploads_enabled=False)

        response = self.client.post(self.pictures_url, {"author": "Slider"})

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Picture.objects.exists())

    def test_toggle_reenables_uploads(self):
        toggle_url = reverse("set_upload-list")
        self.assertEqual(self.client.post(toggle_url, False, format="json").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(toggle_url, True, format="json").status_code, status.HTTP_200_OK)

        response = self.client.post(self.pictures_url, {"author": "Slider", "file": self.upload()})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_disabled_uploads_block_replacement_and_allow_metadata_edits(self):
        self.configuration.default_visibility = True
        self.configuration.uploads_enabled = False
        self.configuration.save()
        picture = Picture.objects.create(author="Slider", file=self.upload())
        detail_url = reverse("picture-detail", args=[picture.pk])

        for method in (self.client.put, self.client.patch):
            response = method(detail_url, {"author": "Slider", "file": self.upload("replacement.webp")})
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.patch(detail_url, {"author": "Updated"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        picture.refresh_from_db()
        self.assertEqual(picture.author, "Updated")
        self.assertEqual(picture.file.name, "picture.webp")
