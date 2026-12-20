from django.urls import include, path

urlpatterns = [path("", include("stats.urls"))]
