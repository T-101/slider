from rest_framework.serializers import ModelSerializer, ReadOnlyField

from slider.models import Picture


class PictureSerializer(ModelSerializer):
    url = ReadOnlyField(source="file.url")

    class Meta:
        model = Picture
        exclude = ['modified', 'visible']


class PictureVisibilitySerializer(ModelSerializer):
    url = ReadOnlyField(source="file.url")

    class Meta:
        model = Picture
        fields = ['id', 'url', 'author', 'created', 'visible']
        read_only_fields = ['id', 'url', 'author', 'created']
