from django.urls import path, include

urlpatterns = [
    path("api/", include("routes.urls")),
    path("", include("routes.urls_frontend")),
]
