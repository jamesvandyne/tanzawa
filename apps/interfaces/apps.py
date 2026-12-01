from django import apps


class InterfacesConfig(apps.AppConfig):
    name = "interfaces"

    def ready(self):
        from . import signals  # noqa: F401
