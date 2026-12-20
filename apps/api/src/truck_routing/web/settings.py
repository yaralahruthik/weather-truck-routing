"""Django settings. There is no database, login, session or cookie, so nothing is secret here."""

DEBUG = False
SECRET_KEY = "unused: nothing is signed"
ALLOWED_HOSTS = ["*"]  # No link or redirect is ever built from the host name.
ROOT_URLCONF = "truck_routing.web.urls"
INSTALLED_APPS: list[str] = []
MIDDLEWARE: list[str] = []
DATABASES: dict[str, object] = {}
USE_TZ = True
USE_I18N = False
TIME_ZONE = "UTC"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        # At INFO, httpx logs every URL, and URLs hold API keys.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
