import os
from importlib.util import find_spec
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False, interpolate=False)
DEBUG = os.getenv("DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("SECRET_KEY") or ("outcomia-local-development" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("Set SECRET_KEY in production")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if render_hostname:
    ALLOWED_HOSTS.append(render_hostname)
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "academics",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / os.getenv("OUTCOMIA_SQLITE_PATH", "db.sqlite3"),
    # Two sign-ins at once used to fail with "database is locked": take the write
    # lock at the start of a transaction and wait for it instead of giving up.
    "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE", "init_command": "PRAGMA journal_mode=WAL;"},
}}
if os.getenv("DATABASE_URL"):
    from psycopg.conninfo import conninfo_to_dict

    database_options = conninfo_to_dict(os.environ["DATABASE_URL"])
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database_options.pop("dbname"),
        "USER": database_options.pop("user", ""),
        "PASSWORD": database_options.pop("password", ""),
        "HOST": database_options.pop("host", ""),
        "PORT": database_options.pop("port", ""),
        "OPTIONS": database_options,
    }
elif os.getenv("POSTGRES_HOST"):
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql", "HOST": os.environ["POSTGRES_HOST"],
        "NAME": os.getenv("POSTGRES_DB", "outcomia"), "USER": os.getenv("POSTGRES_USER", "outcomia"),
        "PASSWORD": os.environ["POSTGRES_PASSWORD"], "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }
AUTH_USER_MODEL = "academics.User"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"
RETAKE_POLICY = os.getenv("RETAKE_POLICY", "latest")
LANGUAGE_CODE = "en-us"
LANGUAGES = [("en", "English"), ("tr", "Türkçe")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Istanbul"
USE_TZ = True
# A server without a domain name has no HTTPS; it must opt out of secure cookies explicitly.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("SECURE_COOKIES", "0" if DEBUG else "1") == "1"
# Browsers share cookies between ports of one address, so another Django site on the
# same server would overwrite the default names and sign people out.
SESSION_COOKIE_NAME = "outcomia_session"
CSRF_COOKIE_NAME = "outcomia_csrf"
APP_VERSION = os.getenv("APP_VERSION", "")

STATIC_ROOT = BASE_DIR / os.getenv("STATIC_ROOT", "staticfiles")

if find_spec("whitenoise"):
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")


AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
CSRF_TRUSTED_ORIGINS = [origin for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if origin]
if render_hostname:
    CSRF_TRUSTED_ORIGINS.append(f"https://{render_hostname}")
if DEBUG:
    # GitHub Codespaces serves the development server on https://<name>-8000.app.github.dev.
    ALLOWED_HOSTS.append(".app.github.dev")
    CSRF_TRUSTED_ORIGINS += ["https://*.app.github.dev", "https://localhost:8000"]
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))

GRADE_EMAIL_ENABLED = os.getenv("GRADE_EMAIL_ENABLED") == "1"
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
EMAIL_TIMEOUT = 6
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "outcomia@localhost")

# Department analytics may be shared through Redis. Sessions stay in the database,
# so losing the cache never signs anyone out.
REDIS_URL = os.getenv("REDIS_URL", "")
if REDIS_URL:
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL,
        "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 1},
    }}
ANALYTICS_CACHE_SECONDS = max(0, min(60, int(os.getenv("ANALYTICS_CACHE_SECONDS") or ("30" if REDIS_URL else "0"))))

# Fictional demo accounts are refused outside development unless this is set on purpose.
ALLOW_DEMO_DATA = os.getenv("OUTCOMIA_ALLOW_DEMO") == "1"
if os.getenv("OUTCOMIA_TRUST_HTTPS_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

THRESHOLD_EMAIL_ENABLED = os.getenv("THRESHOLD_EMAIL_ENABLED") == "1"
