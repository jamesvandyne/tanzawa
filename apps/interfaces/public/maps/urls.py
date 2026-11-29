from django.urls import path

from . import views

urlpatterns = [
    path("maps", views.maps_index, name="maps"),
    path("maps/cluster", views.cluster_map, name="cluster_map"),
    path("maps/on-this-day", views.on_this_day_map, name="on_this_day_map"),
]
