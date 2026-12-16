"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from config.settings import show_toolbar

from rest_framework import routers

from slider.api.v1.routers import router as v1entry_router

v1router = routers.DefaultRouter() if settings.DEBUG else routers.SimpleRouter()
v1router.registry.extend(v1entry_router.registry)

urlpatterns = [
    path('djadmin/', admin.site.urls),
    path('api/v1/', include(v1router.urls)),
    path('', include('slider.urls'))
]

if show_toolbar():
    import debug_toolbar

    urlpatterns = [path('__debug__/', include(debug_toolbar.urls))] + urlpatterns

if show_toolbar() and not settings.SLIDER_HOST:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
