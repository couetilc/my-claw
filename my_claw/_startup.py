"""Captures the earliest possible timestamp when Python starts importing this module.

Import this at the very top of manage.py and asgi.py, before django.setup().
"""

import time

t0_ns = time.time_ns()
t0_monotonic = time.monotonic()

# Set by EventsConfig.ready() so middleware and atexit can reference the process event
process_event_pk = None
