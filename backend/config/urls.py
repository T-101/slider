from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from slider.api.v1.routers import router

urlpatterns = [
    path('djadmin/', admin.site.urls),
    path('api/v1/', include(router.urls)),
    path('', include('slider.urls'))
]

if settings.SHOW_DEBUG_TOOLBAR:
    import debug_toolbar

    urlpatterns = [path('__debug__/', include(debug_toolbar.urls))] + urlpatterns
    if not settings.SLIDER_HOST:
        urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
