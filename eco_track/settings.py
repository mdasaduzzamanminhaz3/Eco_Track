"""
Django settings for eco_track project.

All secrets and deployment-specific values come from environment variables
(see .env.example). Nothing sensitive is hardcoded.
"""

import datetime
import os
from pathlib import Path

import dj_database_url
from decouple import config
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = config("DEBUG", default=False, cast=bool)

# SECURITY: the previously committed key must be considered public forever.
# Production MUST set a fresh random SECRET_KEY in the environment.
SECRET_KEY = config("SECRET_KEY", default="")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-dev-only-change-me"
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY environment variable is required when DEBUG=False. "
            "Generate a new random key and set it in your deployment variables."
        )

ALLOWED_HOSTS = [
    host.strip()
    for host in config(
        "ALLOWED_HOSTS",
        default="localhost,127.0.0.1,.up.railway.app,ecotrack-production-6bb8.up.railway.app",
    ).split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "channels",
    "users",
    "waste",
    "rewards",
    "chat",
    "api",
    "notifications",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "djoser",
    "drf_spectacular",
]

# Cloudinary media storage is opt-in via environment variables; without
# them uploads fall back to local disk (fine for development only).
CLOUDINARY_CONFIGURED = bool(
    config("CLOUDINARY_URL", default="")
    or (
        config("CLOUDINARY_CLOUD_NAME", default="")
        and config("CLOUDINARY_API_KEY", default="")
        and config("CLOUDINARY_API_SECRET", default="")
    )
)
if CLOUDINARY_CONFIGURED:
    INSTALLED_APPS += ["cloudinary", "cloudinary_storage"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "eco_track.urls"
AUTH_USER_MODEL = "users.CustomUser"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "eco_track.wsgi.application"
ASGI_APPLICATION = "eco_track.asgi.application"

_default_cors = "http://localhost:5173,https://eco-track-client-phi.vercel.app"
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in config("CORS_ALLOWED_ORIGINS", default=_default_cors).split(",")
    if origin.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in config(
        "CSRF_TRUSTED_ORIGINS",
        default="https://eco-track-client-phi.vercel.app,https://ecotrack-production-6bb8.up.railway.app,http://localhost:5173",
    ).split(",")
    if origin.strip()
]

# --- HTTPS hardening (production) ---------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=31536000, cast=int)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

# --- Database -------------------------------------------------------------
_database_url = config("DATABASE_URL", default="")
if not _database_url:
    if DEBUG:
        _database_url = f"sqlite:///{BASE_DIR / 'db.sqlite3'}"
    else:
        raise ImproperlyConfigured(
            "DATABASE_URL environment variable is required when DEBUG=False."
        )
# Railway's private-networking Postgres does not offer SSL, so requiring it
# breaks every database query. Opt in explicitly with DATABASE_SSL_REQUIRE=True
# when the database endpoint supports it.
_ssl_require = config("DATABASE_SSL_REQUIRE", default=False, cast=bool)
DATABASES = {
    "default": dj_database_url.parse(
        _database_url,
        conn_max_age=600,
        ssl_require=_ssl_require,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = config("TIME_ZONE", default="Asia/Dhaka")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {
        "BACKEND": (
            "cloudinary_storage.storage.MediaCloudinaryStorage"
            if CLOUDINARY_CONFIGURED
            else "django.core.files.storage.FileSystemStorage"
        ),
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "eco_track.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "eco_track.throttles.AuthRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/hour",
        "user": "2000/hour",
        "auth": "30/hour",
    },
}

# --- Email ------------------------------------------------------------------
# Port 465 uses implicit SSL, port 587 uses STARTTLS. Derive the flags from
# the port unless explicitly overridden, so the two can never mismatch.
EMAIL_BACKEND = config(
    "EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
# Never let a slow/broken SMTP server hang a request (password reset
# was observed hanging 30s+ live).
EMAIL_TIMEOUT = config("EMAIL_TIMEOUT", default=10, cast=int)
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
if "EMAIL_USE_SSL" in os.environ:
    EMAIL_USE_SSL = config("EMAIL_USE_SSL", cast=bool)
else:
    EMAIL_USE_SSL = EMAIL_PORT == 465
if "EMAIL_USE_TLS" in os.environ:
    EMAIL_USE_TLS = config("EMAIL_USE_TLS", cast=bool)
else:
    EMAIL_USE_TLS = EMAIL_PORT == 587
DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER or "no-reply@ecotrack.com"
)

BACKEND_URL = config(
    "BACKEND_URL", default="https://ecotrack-production-6bb8.up.railway.app"
)
FRONTEND_URL = config("FRONTEND_URL", default="https://eco-track-client-phi.vercel.app")

DJOSER = {
    "EMAIL": {
        "activation": "users.email.ActivationEmail",
        "password_reset": "users.email.PasswordResetEmail",
        "confirmation": "users.email.ConfirmationEmail",
    },
    "EMAIL_FRONTEND_PROTOCOL": config("FRONTEND_PROTOCOL", default="https"),
    "EMAIL_FRONTEND_DOMAIN": config(
        "FRONTEND_DOMAIN", default="eco-track-client-phi.vercel.app"
    ),
    "LOGIN_FIELD": "email",
    "USER_CREATE_PASSWORD_RETYPE": True,
    # Keep activation email off until SMTP credentials are configured in the
    # deployment environment; enabling it without them would break signup.
    "SEND_ACTIVATION_EMAIL": config("SEND_ACTIVATION_EMAIL", default=False, cast=bool),
    "ACTIVATION_URL": "activate/{uid}/{token}",
    "SEND_CONFIRMATION_EMAIL": False,
    "PASSWORD_RESET_CONFIRM_URL": "password-reset-confirm/{uid}/{token}",
    "SITE_NAME": "EcoTrack",
    "SERIALIZERS": {
        "user_create": "users.serializers.CustomUserCreateSerializer",
        "user_create_mixin": "users.serializers.CustomUserSerializer",
        "user": "users.serializers.CustomUserSerializer",
        "current_user": "users.serializers.CustomUserSerializer",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": datetime.timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": datetime.timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Eco Track API Project",
    "DESCRIPTION": "EcoTrack waste management and recycling platform API.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1/",
    "PREPROCESSING_FILTERS": ["drf_spectacular.preprocessing.sanitize_namespaces"],
    "SECURITY": [{"BearerAuth": []}],
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "BearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
                "description": "Enter your JWT Access Token here.",
            }
        }
    },
}

_redis_url = config("REDIS_URL", default="")
if _redis_url:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [_redis_url]},
        }
    }
else:
    # Local development / single-instance fallback so chat still works
    # without Redis. Production should set REDIS_URL.
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
