from django.urls import path

from truck_routing.api import api

urlpatterns = [path("api/", api.urls)]
handler404 = "truck_routing.api.not_found"
