"""
Django settings for northwind project.
"""

import os
import tomllib
from pathlib import Path

from django.contrib.messages import constants as message_levels

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load configuration from config.toml, or from the file named in NORTHWIND_CONFIG
CONFIG_PATH = BASE_DIR / os.environ.get("NORTHWIND_CONFIG", "config.toml")
if not CONFIG_PATH.exists():
    raise FileNotFoundError(
        f"No settings found at {CONFIG_PATH}. "
        "Copy config.example.toml to config.toml and fill in your database and secret key values."
    )
# utf-8-sig also reads files that Windows PowerShell saved with a byte order mark
config = tomllib.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))

# --- Security ---
SECRET_KEY = config["django"]["secret_key"]
DEBUG = config["django"]["debug"]
ALLOWED_HOSTS = config["django"]["allowed_hosts"]

# --- Application definition ---
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    # Makes runserver leave static files to WhiteNoise, so that browsers notice changed files
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    # Third party
    "crispy_forms",
    "crispy_bootstrap5",
    # Project apps
    "main.apps.MainConfig",
    "account.apps.AccountConfig",
    "stock.apps.StockConfig",
    "portal.apps.PortalConfig",
    "simulation.apps.SimulationConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "northwind.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "main" / "templates",
            BASE_DIR / "account" / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "northwind.wsgi.application"

# --- Database ---
DATABASES = {
    "default": {
        "ENGINE": config["database"]["engine"],
        "NAME": config["database"]["name"],
        "USER": config["database"]["user"],
        "PASSWORD": config["database"]["password"],
        "HOST": config["database"]["host"],
        "PORT": config["database"]["port"],
        # Opening a connection takes longer than building most pages, so requests share a pool of
        # them. The health check replaces connections that died in a database restart. It does so
        # one by one and slower every time, so the pool only keeps one when nobody visits. When
        # the database is down, a page gives up after ``timeout`` seconds.
        "OPTIONS": {"pool": {"min_size": 1, "max_size": 10, "timeout": 5}},
        "CONN_HEALTH_CHECKS": True,
    }
}

# --- Password validation ---
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalization ---
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Europe/Oslo"
USE_I18N = True
USE_TZ = True

# --- Static files ---
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "productionfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --- Default primary key field type ---
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Crispy Forms ---
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# --- Messages ---
# Bootstrap calls its red alert "danger"
MESSAGE_TAGS = {message_levels.ERROR: "danger"}

# --- Login/Logout redirects ---
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

# --- Security hardening ---
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"

# --- Https ---
https = config.get("https", {})
HTTPS_ENABLED = https.get("enabled", not DEBUG)
SECURE_SSL_REDIRECT = HTTPS_ENABLED
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SECURE_HSTS_SECONDS = https.get("hsts_seconds", 0)

# Visitors can send these headers themselves, so they only count when your own proxy sets them
BEHIND_PROXY = https.get("behind_proxy", False)
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- Caching ---
# Counts sign-in attempts, see main/sign_in_limit.py. A full cache forgets its oldest entries, so
# it has room for more names than anyone can try in a few minutes.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "northwind-cache",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}

