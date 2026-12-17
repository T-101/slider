from django.contrib import admin
from django.utils.html import format_html
from solo.admin import SingletonModelAdmin

from .models import Picture, Settings


@admin.register(Settings)
class SettingsAdmin(SingletonModelAdmin):
    list_display = ['id', 'title', 'layout', 'default_visibility']

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return fields if request.user.is_superuser else (*fields, 'layout')


@admin.register(Picture)
class PictureAdmin(admin.ModelAdmin):
    list_display = ['id', 'author', 'image_preview', 'visible', 'created']
    date_hierarchy = 'created'
    list_filter = ['created', 'visible']
    list_editable = ["visible"]
    search_fields = ['author']

    readonly_fields = ['image_preview']

    @admin.display(description='Picture')
    def image_preview(self, obj):
        if obj.file:
            return format_html('<img src="{}" width="100" />', obj.file.url)
        return ''
