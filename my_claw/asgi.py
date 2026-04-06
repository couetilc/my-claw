"""ASGI config for my_claw project."""

import my_claw._startup  # noqa: F401 — capture t0 before django.setup()

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'my_claw.settings')

application = get_asgi_application()
