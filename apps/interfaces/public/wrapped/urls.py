from django.urls import path

from . import views

urlpatterns = [
    path("wrapped/", views.index, name="wrapped"),
    path("wrapped/<int:year>/", views.year_in_review, name="year_in_review"),
]
