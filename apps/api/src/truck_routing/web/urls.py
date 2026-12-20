from django.urls import path

from truck_routing.web.api import api

urlpatterns = [path("api/", api.urls)]
