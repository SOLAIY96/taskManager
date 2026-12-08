
from .settings import INSTALLED_APPS, MIDDLEWARE

DEBUG = False

# Disable production security redirects during tests.
SECURE_SSL_REDIRECT = False

# Remove debug toolbar if installed.
if "debug_toolbar" in INSTALLED_APPS:
    INSTALLED_APPS.remove("debug_toolbar")

MIDDLEWARE = [
    middleware
    for middleware in MIDDLEWARE
    if "debug_toolbar" not in middleware
]
