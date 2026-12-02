from django import urls

from . import views

# Overrides django-webmention's urls. Its middleware reverses "webmention:receive".
app_name = "webmention"

urlpatterns = [
    urls.path("receive", views.receive, name="receive"),
]
