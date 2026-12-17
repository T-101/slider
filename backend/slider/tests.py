from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from PIL import ExifTags, Image, ImageCms, ImageSequence, PngImagePlugin
from rest_framework import status
from rest_framework.test import APITestCase

from slider.admin import PictureAdmin
from slider.models import Picture, Settings


def webp_upload(name="picture.webp"):
    with BytesIO() as data:
        Image.new("RGB", (1, 1)).save(data, format="WEBP")
        return SimpleUploadedFile(name, data.getvalue(), content_type="image/webp")


class PictureUploadSwitchTests(APITestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        self.configuration = Settings.load()
        media_root = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media_root))
        user = get_user_model().objects.create_user(username="moderator", is_staff=True)
        self.client.force_authenticate(user)
        self.pictures_url = reverse("picture-list")

    def test_create_uses_current_setting_even_when_cache_is_stale(self):
        Settings.objects.filter(pk=self.configuration.pk).update(uploads_enabled=False)

        response = self.client.post(self.pictures_url, {"author": "Slider"})

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Picture.objects.exists())

    def test_toggle_reenables_uploads(self):
        toggle_url = reverse("set_upload-list")
        self.assertEqual(self.client.post(toggle_url, False, format="json").status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(toggle_url, True, format="json").status_code, status.HTTP_200_OK)

        response = self.client.post(self.pictures_url, {"author": "Slider", "file": webp_upload()})

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_toggle_rejects_non_boolean_values(self):
        self.configuration.uploads_enabled = False
        self.configuration.save()

        for value in ("true", 1, {"uploads_enabled": True}):
            with self.subTest(value=value):
                response = self.client.post(reverse("set_upload-list"), value, format="json")

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.configuration.refresh_from_db()
        self.assertFalse(self.configuration.uploads_enabled)

    def test_disabled_uploads_block_replacement_and_allow_metadata_edits(self):
        self.configuration.default_visibility = True
        self.configuration.uploads_enabled = False
        self.configuration.save()
        picture = Picture.objects.create(author="Slider", file=webp_upload())
        detail_url = reverse("picture-detail", args=[picture.pk])

        for method in (self.client.put, self.client.patch):
            response = method(detail_url, {"author": "Slider", "file": webp_upload("replacement.webp")})
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.client.patch(detail_url, {"author": "Updated"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        picture.refresh_from_db()
        self.assertEqual(picture.author, "Updated")
        self.assertEqual(picture.file.name, "picture.webp")


class PublicUploadTests(TestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        self.configuration = Settings.load()
        media_root = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media_root))
        self.url = reverse("slider:index")

    def test_anonymous_upload_obeys_default_visibility(self):
        for visible in (False, True):
            with self.subTest(visible=visible):
                self.configuration.default_visibility = visible
                self.configuration.save()
                author = "Photographer" if visible else "."
                response = self.client.post(self.url, {"author": author, "file": webp_upload()})

                self.assertRedirects(response, self.url, fetch_redirect_response=False)
                picture = Picture.objects.get(author=author)
                self.assertEqual(picture.visible, visible)
                self.assertTrue(picture.file.storage.exists(picture.file.name))

    def test_disabled_public_upload_stores_no_picture_or_file(self):
        self.configuration.uploads_enabled = False
        self.configuration.save()

        response = self.client.post(self.url, {"author": "Photographer", "file": webp_upload()})

        self.assertContains(response, "Image upload disabled")
        self.assertFalse(Picture.objects.exists())
        self.assertEqual(list(Path(settings.MEDIA_ROOT).iterdir()), [])

    def test_public_upload_reports_missing_file(self):
        response = self.client.post(self.url, {"author": "Photographer"})

        self.assertFormError(response.context["form"], "file", "This field is required.")
        self.assertFalse(Picture.objects.exists())


@override_settings(ALLOWED_HOSTS=["testserver"], DEBUG=False)
class LanguageViewTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(translation.override("en"))

    def test_supported_language_sets_cookie_and_returns_to_same_host(self):
        referrer = "https://testserver/slider/"

        response = self.client.get(reverse("slider:set-language", args=["FI"]), secure=True, HTTP_REFERER=referrer)

        self.assertRedirects(response, referrer, fetch_redirect_response=False)
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "fi")

    def test_missing_or_untrusted_referrer_returns_home(self):
        for headers in (
            {},
            {"HTTP_REFERER": "https://example.com/"},
            {"HTTP_REFERER": "http://testserver/slider/"},
        ):
            with self.subTest(headers=headers):
                response = self.client.get(reverse("slider:set-language", args=["en"]), secure=True, **headers)

                self.assertRedirects(response, reverse("slider:index"), fetch_redirect_response=False)

    def test_unsupported_language_does_not_replace_cookie(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fi"

        response = self.client.get(reverse("slider:set-language", args=["zz-invalid"]), secure=True)

        self.assertRedirects(response, reverse("slider:index"), fetch_redirect_response=False)
        self.assertNotIn(settings.LANGUAGE_COOKIE_NAME, response.cookies)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "fi")


class PictureVisibilityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.moderator = get_user_model().objects.create_user(username="moderator", is_staff=True)
        cls.viewer = get_user_model().objects.create_user(username="viewer")
        now = timezone.now()
        cls.visible, cls.hidden = Picture.objects.bulk_create([
            Picture(author="Visible", file="visible.webp", visible=True, created=now - timedelta(days=1)),
            Picture(author="Hidden", file="hidden.webp", visible=False, created=now),
        ])

    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        self.moderation_url = reverse("picture_visibility-list")

    def test_staff_list_can_filter_by_visibility_and_defaults_to_newest_first(self):
        self.client.force_authenticate(self.moderator)
        for query, expected in (
            ({}, [self.hidden.pk, self.visible.pk]),
            ({"visible": "TRUE"}, [self.visible.pk]),
            ({"visible": "false"}, [self.hidden.pk]),
        ):
            with self.subTest(query=query):
                response = self.client.get(self.moderation_url, query)

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual([picture["id"] for picture in response.data], expected)

    def test_staff_changes_which_picture_appears_in_public_gallery(self):
        self.client.force_authenticate(self.moderator)
        for picture, visible in ((self.visible, False), (self.hidden, True)):
            detail = reverse("picture_visibility-detail", args=[picture.pk])
            response = self.client.patch(detail, {"visible": visible}, format="json")

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["visible"], visible)

        self.client.force_authenticate(None)
        gallery = self.client.get(reverse("picture-list"))
        self.assertEqual(gallery.status_code, status.HTTP_200_OK)
        self.assertEqual([picture["id"] for picture in gallery.data], [self.hidden.pk])
        hidden_detail = self.client.get(reverse("picture-detail", args=[self.visible.pk]))
        self.assertEqual(hidden_detail.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_and_non_staff_users_cannot_moderate(self):
        detail = reverse("picture_visibility-detail", args=[self.hidden.pk])
        for user in (None, self.viewer):
            with self.subTest(user=user):
                self.client.force_authenticate(user)

                self.assertEqual(self.client.get(self.moderation_url).status_code, status.HTTP_403_FORBIDDEN)
                response = self.client.patch(detail, {"visible": True}, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.hidden.refresh_from_db()
        self.assertFalse(self.hidden.visible)


class PictureAdminTests(SimpleTestCase):
    @override_settings(MEDIA_URL="/media/")
    def test_preview_renders_picture_url_and_handles_empty_file(self):
        picture_admin = PictureAdmin(Picture, admin.site)
        self.assertEqual(picture_admin.image_preview(Picture()), "")
        self.assertHTMLEqual(
            picture_admin.image_preview(Picture(file="preview.webp")),
            '<img src="/media/preview.webp" width="100">',
        )


class SiteLayoutTests(TestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        self.site = Settings.load()
        self.settings_url = reverse("admin:slider_settings_change", args=[self.site.pk])

    def test_existing_design_is_the_default(self):
        self.assertEqual(self.site.layout, Settings.Layout.V0)
        self.assertNotContains(self.client.get(reverse("slider:index")), '<body class="layout-snazzy">')
        self.assertNotContains(self.client.get(reverse("slider:slider")), 'class="reveal snazzy-slideshow"')

    def test_superuser_can_switch_layouts_through_django_admin(self):
        self.client.force_login(get_user_model().objects.create_superuser(username="owner"))
        form = self.client.get(self.settings_url)
        self.assertContains(form, "Slider v0")
        self.assertContains(form, "Slider: Snazzy")

        response = self.client.post(self.settings_url, {
            "title": "Event gallery", "description": "A night to remember",
            "layout": Settings.Layout.SNAZZY, "uploads_enabled": "on",
        })
        self.assertEqual(response.status_code, 302)
        self.site.set_cache()  # Simulate a worker holding the previous layout.

        upload = self.client.get(reverse("slider:index"))
        self.assertContains(upload, "snazzy-upload-intro")
        self.assertContains(upload, "Event gallery")
        self.assertContains(upload, "slider/layouts/snazzy.css")
        self.assertContains(upload, 'id="dropzone"')
        self.assertRegex(upload.content.decode(), r"(?s)<blockquote>.*?A night to remember.*?</blockquote>")
        self.assertContains(upload, "fa-brands fa-github")
        self.assertNotContains(upload, f'href="{reverse("slider:slider")}"')
        self.assertContains(self.client.get(reverse("slider:slider")), "snazzy-slideshow-title")

        response = self.client.post(self.settings_url, {"title": "Event gallery", "layout": Settings.Layout.V0})
        self.assertEqual(response.status_code, 302)
        self.site.refresh_from_db()
        self.assertEqual(self.site.layout, Settings.Layout.V0)
        self.assertNotContains(self.client.get(reverse("slider:index")), '<body class="layout-snazzy">')

    def test_staff_with_settings_permission_cannot_change_layout(self):
        staff = get_user_model().objects.create_user(username="editor", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label="slider", codename="change_settings"))
        self.client.force_login(staff)

        response = self.client.post(self.settings_url, {"title": "Edited title", "layout": Settings.Layout.SNAZZY})

        self.assertEqual(response.status_code, 302)
        self.site.refresh_from_db()
        self.assertEqual(self.site.title, "Edited title")
        self.assertEqual(self.site.layout, Settings.Layout.V0)


class PictureStorageTests(TestCase):
    def setUp(self):
        self.addCleanup(Settings.clear_cache)
        media_root = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media_root))

    def test_deleting_picture_removes_stored_file(self):
        picture = Picture.objects.create(author="Photographer", file=webp_upload())
        path = Path(picture.file.path)
        self.assertTrue(path.is_file())

        picture.delete()

        self.assertFalse(path.exists())
        self.assertFalse(Picture.objects.exists())

    def test_deleting_picture_succeeds_when_file_is_already_missing(self):
        picture = Picture.objects.create(author="Photographer", file=webp_upload())
        Path(picture.file.path).unlink()

        picture.delete()

        self.assertFalse(Picture.objects.exists())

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
        for orientation, size in ((1, (3, 2)), (6, (2, 3))):
            with self.subTest(orientation=orientation), BytesIO() as data:
                exif = Image.Exif()
                exif[ExifTags.Base.Orientation] = orientation
                first_frame.save(
                    data, format="WEBP", save_all=True, append_images=[second_frame], lossless=True,
                    duration=[100, 250], loop=2, exif=exif, xmp=b"<metadata>Private comment</metadata>",
                )
                upload = SimpleUploadedFile(f"animation-{orientation}.webp", data.getvalue())
                picture = Picture.objects.create(author="Slider", file=upload)

                with picture.file.open() as file, Image.open(file) as saved:
                    self.assertEqual(saved.n_frames, 2)
                    self.assertEqual(saved.info["loop"], 2)
                    self.assertEqual(saved.size, size)
                    self.assertFalse(saved.getexif())
                    self.assertNotIn("xmp", saved.info)
                    durations = []
                    for frame in ImageSequence.Iterator(saved):
                        frame.load()
                        durations.append(frame.info["duration"])
                    self.assertEqual(durations, [100, 250])
