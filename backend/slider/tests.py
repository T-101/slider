from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import ExifTags, Image, ImageCms, ImageSequence, PngImagePlugin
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


class PictureMetadataTests(TestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        media_root = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media_root))

    def test_uploads_strip_metadata_and_apply_orientation(self):
        exif = Image.Exif()
        exif[ExifTags.Base.Orientation] = 6
        exif[ExifTags.Base.Artist] = "Photographer"
        icc_profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        png_info = PngImagePlugin.PngInfo()
        png_info.add_text("Comment", "Private comment")

        for image_format, extension, options in (
            ("PNG", "png", {"pnginfo": png_info}),
            ("WEBP", "webp", {"xmp": b"<metadata>Private comment</metadata>"}),
        ):
            with self.subTest(image_format=image_format), BytesIO() as data:
                Image.new("RGB", (3, 2)).save(
                    data, format=image_format, exif=exif, icc_profile=icc_profile, **options
                )
                upload = SimpleUploadedFile(f"picture-{extension}.{extension}", data.getvalue())
                picture = Picture.objects.create(author="Slider", file=upload)

                self.assertEqual(picture.file.name, f"picture-{extension}.webp")
                with picture.file.open() as file, Image.open(file) as saved:
                    self.assertEqual(saved.format, "WEBP")
                    self.assertEqual(saved.size, (2, 3))
                    self.assertFalse(saved.getexif())
                    self.assertTrue({"icc_profile", "xmp", "Comment"}.isdisjoint(saved.info))

    def test_webp_animation_keeps_frames_and_timing_without_metadata(self):
        first_frame = Image.new("RGB", (3, 2), "red")
        second_frame = Image.new("RGB", (3, 2), "blue")
        exif = Image.Exif()
        exif[ExifTags.Base.Orientation] = 6
        with BytesIO() as data:
            first_frame.save(
                data, format="WEBP", save_all=True, append_images=[second_frame], lossless=True,
                duration=[100, 250], loop=2, exif=exif, xmp=b"<metadata>Private comment</metadata>",
            )
            upload = SimpleUploadedFile("animation.webp", data.getvalue())

        picture = Picture.objects.create(author="Slider", file=upload)

        with picture.file.open() as file, Image.open(file) as saved:
            self.assertEqual(saved.n_frames, 2)
            self.assertEqual(saved.info["loop"], 2)
            self.assertEqual(saved.size, (2, 3))
            self.assertFalse(saved.getexif())
            self.assertNotIn("xmp", saved.info)
            durations = []
            for frame in ImageSequence.Iterator(saved):
                frame.load()
                durations.append(frame.info["duration"])
            self.assertEqual(durations, [100, 250])
