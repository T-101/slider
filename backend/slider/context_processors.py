from slider.models import Settings


def settings_context(request):
    # Read the saved layout even when another worker handled the admin request.
    settings = Settings.objects.filter(pk=Settings.singleton_instance_id).first()
    return {'settings': settings or Settings.load()}
