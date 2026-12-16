from slider.models import Settings


def settings_context(request):
    return {'settings': Settings.load()}
