from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.core'
    verbose_name = 'Core'

    def ready(self):
        from . import streaming

        streaming.install()  # ASGI'da fayllar xotiraga to'liq o'qilmasin (apps/core/streaming.py)
