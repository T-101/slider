import os
from io import BytesIO

from PIL import ExifTags, Image, ImageOps, ImageSequence
from solo.models import SingletonModel

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import models
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django_extensions.db.models import TimeStampedModel


class Settings(SingletonModel):
    class Layout(models.TextChoices):
        V0 = "v0", "Slider v0"
        SNAZZY = "snazzy", "Slider: Snazzy"

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    default_visibility = models.BooleanField(default=True)
    uploads_enabled = models.BooleanField(default=True)
    offline = models.BooleanField(default=False)
    layout = models.CharField(max_length=16, choices=Layout.choices, default=Layout.V0)

    def set_cache(self):
        cache.set(self.__class__.__name__, self)

    @classmethod
    def clear_cache(cls):
        cache.delete(cls.__name__)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.set_cache()

    @classmethod
    def uploads_are_enabled(cls):
        # Another worker may have changed the switch since this worker cached it.
        settings = cls.objects.filter(pk=cls.singleton_instance_id).first()
        return (settings or cls()).uploads_enabled

    @classmethod
    def load(cls):
        settings = cache.get(cls.__name__)
        if settings is None:
            settings, _ = cls.objects.get_or_create(
                pk=cls.singleton_instance_id,
                defaults={"title": "Title", "description": "Description", "default_visibility": False},
            )
            settings.set_cache()
        return settings

    def __str__(self):
        return self.title


class Picture(TimeStampedModel):
    file = models.ImageField(max_length=255)
    author = models.CharField(max_length=255)
    visible = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        if self.file and not self.file._committed:
            self.normalize_upload()

        if not Settings.load().default_visibility and not self.pk:
            self.visible = False

        super().save(*args, **kwargs)

    def normalize_upload(self):
        filename = self.file.name
        with Image.open(self.file) as image, BytesIO() as buffer:
            is_webp = image.format == "WEBP"
            options = {"lossless": is_webp, "exif": b"", "xmp": b"", "icc_profile": None}
            if not is_webp:
                filename = f"{os.path.splitext(filename)[0]}.webp"

            if is_webp and image.is_animated:
                options.update(save_all=True, loop=image.info["loop"], duration=[])
                orientation = image.getexif().get(ExifTags.Base.Orientation, 1)
                frames = []
                for frame in ImageSequence.Iterator(image):
                    frame.load()
                    options["duration"].append(frame.info["duration"])
                    if 2 <= orientation <= 8:
                        frames.append(ImageOps.exif_transpose(frame))
                if frames:
                    image_to_save = frames[0]
                    options["append_images"] = frames[1:]
                else:
                    image.seek(0)
                    image_to_save = image
            else:
                image_to_save = ImageOps.exif_transpose(image)

            image_to_save.save(buffer, format="WEBP", **options)
            self.file = ContentFile(buffer.getvalue(), name=filename)


@receiver(pre_delete, sender=Picture)
def delete_entry_files(sender, instance, **kwargs):
    try:
        os.remove(instance.file.path)
    except FileNotFoundError:
        pass
