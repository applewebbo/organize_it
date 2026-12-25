import logging
import os
import warnings
from pathlib import Path

import environ
from django.templatetags.static import static
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

# Silence a DeprecationWarning raised by google-genai on Python 3.14+ (it relies
# on a typing internal slated for removal); upstream library issue, not ours.
warnings.filterwarnings(
    "ignore",
    message=".*_UnionGenericAlias.*",
    category=DeprecationWarning,
)

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

env = environ.Env(
    ACCOUNT_DEFAULT_HTTP_PROTOCOL=(str, "https"),
    ALLOWED_HOSTS=(list, []),
    CSRF_COOKIE_SECURE=(bool, True),
    DATABASE_CONN_MAX_AGE=(int, 600),
    DATABASE_SSL_REQUIRE=(bool, True),
    DEBUG=(bool, True),
    POSTGRES_LOCALLY=(bool, False),
    SESSION_COOKIE_SECURE=(bool, True),
    SECURE_HSTS_SECONDS=(int, 60 * 60 * 24 * 365),
    SECURE_SSL_REDIRECT=(bool, True),
)


SECRET_KEY = env("SECRET_KEY")
ENVIRONMENT = env("ENVIRONMENT", default="prod")
APP_VERSION = "2027.1.1"

DEBUG = env.bool("DEBUG")

ALLOWED_HOSTS: list[str] = env("ALLOWED_HOSTS")

# Path for the Django admin, kept out of the default "admin/" to cut down on
# automated scanning; not a real access control (ADMIN access is already
# gated by is_staff/is_superuser).
ADMIN_URL = env("ADMIN_URL", default="admin/")


# Application definition

INSTALLED_APPS = [
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Required so the TemplatesSetting form renderer can find built-in widget templates
    "django.forms",
    # THIRD_PARTY
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "crispy_tailwind",
    "crispy_forms",
    "django_cotton.apps.SimpleAppConfig",
    "django_extensions",
    "django_htmx",
    "django_tailwind_cli",
    "django_q",
    "pwa",
    "storages",
    "cloudinary_storage",
    "dbbackup",
    # INTERNAL_APP
    "trips",
    "accounts",
    "suggestions",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "loaders": [
                (
                    "django.template.loaders.cached.Loader",
                    [
                        "django_cotton.cotton_loader.Loader",
                        "django.template.loaders.filesystem.Loader",
                        "django.template.loaders.app_directories.Loader",
                    ],
                )
            ],
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app_version",
                "accounts.context_processors.user_theme",
                "trips.context_processors.navigation",
            ],
            "builtins": [
                "django_cotton.templatetags.cotton",
            ],
        },
    },
]

UNFOLD = {
    "SITE_TITLE": _("Organize It! Admin"),
    "SITE_HEADER": _("Organize It!"),
    "SITE_URL": "/",
    # Not SITE_LOGO: Unfold replaces the header text entirely with the logo
    # image when SITE_LOGO is set, dropping SITE_HEADER. SITE_ICON instead
    # renders alongside the header text.
    "SITE_ICON": lambda request: static("img/logo.png"),
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    "COLORS": {
        "primary": {
            "50": "oklch(96.72% 0.022 221.81)",
            "100": "oklch(93.62% 0.043 222.71)",
            "200": "oklch(87.48% 0.083 224.91)",
            "300": "oklch(82.18% 0.117 226.54)",
            "400": "oklch(77.41% 0.143 230.48)",
            "500": "oklch(73.46% 0.159 236.36)",
            "600": "oklch(62.37% 0.133 235.63)",
            "700": "oklch(50.76% 0.107 234.44)",
            "800": "oklch(38.16% 0.079 233.38)",
            "900": "oklch(24.71% 0.048 228.26)",
            "950": "oklch(16.9% 0.031 222.65)",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        # Custom grouping instead of Unfold's default per-Django-app list:
        # allauth.account and allauth.socialaccount are two separate apps
        # that otherwise render as two near-identical "Account"/"Accounts"
        # boxes in the sidebar; here their models are merged under one
        # "Login" group instead.
        "navigation": [
            {
                "title": _("Analytics"),
                "collapsible": False,
                "items": [
                    {
                        "title": _("Usage Statistics"),
                        "icon": "bar_chart",
                        "link": reverse_lazy("admin-stats"),
                    },
                ],
            },
            {
                "title": _("Trips"),
                "icon": "flight",
                "collapsible": True,
                "items": [
                    {
                        "title": _("Trips"),
                        "icon": "luggage",
                        "link": reverse_lazy("admin:trips_trip_changelist"),
                    },
                    {
                        "title": _("Days"),
                        "icon": "calendar_today",
                        "link": reverse_lazy("admin:trips_day_changelist"),
                    },
                    {
                        "title": _("Experiences"),
                        "icon": "hiking",
                        "link": reverse_lazy("admin:trips_experience_changelist"),
                    },
                    {
                        "title": _("Meals"),
                        "icon": "restaurant",
                        "link": reverse_lazy("admin:trips_meal_changelist"),
                    },
                    {
                        "title": _("Stays"),
                        "icon": "hotel",
                        "link": reverse_lazy("admin:trips_stay_changelist"),
                    },
                    {
                        "title": _("Expenses"),
                        "icon": "payments",
                        "link": reverse_lazy("admin:trips_expense_changelist"),
                    },
                    {
                        "title": _("Family units"),
                        "icon": "groups",
                        "link": reverse_lazy("admin:trips_familyunit_changelist"),
                    },
                    {
                        "title": _("Expense participants"),
                        "icon": "person",
                        "link": reverse_lazy(
                            "admin:trips_expenseparticipant_changelist"
                        ),
                    },
                    {
                        "title": _("Links"),
                        "icon": "link",
                        "link": reverse_lazy("admin:trips_link_changelist"),
                    },
                ],
            },
            {
                "title": _("Users"),
                "icon": "person",
                "collapsible": True,
                "items": [
                    {
                        "title": _("Users"),
                        "icon": "person",
                        "link": reverse_lazy("admin:accounts_customuser_changelist"),
                    },
                    {
                        "title": _("Profiles"),
                        "icon": "badge",
                        "link": reverse_lazy("admin:accounts_profile_changelist"),
                    },
                ],
            },
            {
                # pgettext_lazy, not gettext_lazy: "Login" already has an
                # existing translation ("Entra", the verb) elsewhere in the
                # Django/allauth catalogs; this is a noun (section title) and
                # needs its own, separately-translatable catalog entry.
                "title": pgettext_lazy("admin sidebar section", "Login"),
                "icon": "login",
                "collapsible": True,
                "items": [
                    {
                        "title": _("Email addresses"),
                        "icon": "mail",
                        "link": reverse_lazy("admin:account_emailaddress_changelist"),
                    },
                    {
                        "title": _("Social accounts"),
                        "icon": "link",
                        "link": reverse_lazy(
                            "admin:socialaccount_socialaccount_changelist"
                        ),
                    },
                    {
                        "title": _("Social applications"),
                        "icon": "apps",
                        "link": reverse_lazy(
                            "admin:socialaccount_socialapp_changelist"
                        ),
                    },
                    {
                        "title": _("Social application tokens"),
                        "icon": "key",
                        "link": reverse_lazy(
                            "admin:socialaccount_socialtoken_changelist"
                        ),
                    },
                ],
            },
        ],
    },
    "STYLES": [
        lambda request: static("css/admin-custom.css"),
    ],
}

# Resolve Form/Field ``template_name`` against the project TEMPLATES engine so
# forms can ship their own presentation templates from BASE_DIR/templates.
FORM_RENDERER = "django.forms.renderers.TemplatesSetting"

WSGI_APPLICATION = "core.wsgi.application"


# Database
# https://docs.djangoproject.com/en/4.1/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Password validation
# https://docs.djangoproject.com/en/4.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/4.1/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Europe/Rome"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/4.1/howto/static-files/

STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_URL = "/static/"

MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"

# Progressive Web App (django-pwa)
PWA_APP_NAME = "Organize It"
PWA_APP_DESCRIPTION = "Organize your next trip"
PWA_APP_THEME_COLOR = "#FFFFFF"
PWA_APP_BACKGROUND_COLOR = "#FFFFFF"
PWA_APP_DISPLAY = "standalone"
PWA_APP_SCOPE = "/"
PWA_APP_ORIENTATION = "any"
PWA_APP_START_URL = "/"
PWA_APP_STATUS_BAR_COLOR = "default"
PWA_APP_DIR = "ltr"
PWA_APP_LANG = "en-US"
PWA_APP_ICONS = [
    {
        "src": "/static/img/android-chrome-192x192.png",
        "sizes": "192x192",
        "type": "image/png",
        "purpose": "any",
    },
    {
        "src": "/static/img/android-chrome-512x512.png",
        "sizes": "512x512",
        "type": "image/png",
        "purpose": "any",
    },
    {
        "src": "/static/img/maskable-icon-512x512.png",
        "sizes": "512x512",
        "type": "image/png",
        "purpose": "maskable",
    },
]
PWA_APP_ICONS_APPLE = [{"src": "/static/img/apple-touch-icon.png", "sizes": "180x180"}]
PWA_APP_OFFLINE_URL = "/offline/"
PWA_APP_DEBUG_MODE = DEBUG
PWA_SERVICE_WORKER_PATH = BASE_DIR / "static" / "js" / "serviceworker.js"
# Register the service worker only outside DEBUG: a caching worker plus the
# browser-reload SSE stream make local development noisy and serve stale assets.
PWA_ENABLED = not DEBUG

# Default primary key field type
# https://docs.djangoproject.com/en/4.1/ref/settings/#default-auto-field


AUTH_USER_MODEL = "accounts.CustomUser"

LOGIN_REDIRECT_URL = "/"


# SITES

SITE_ID = 1

# SECURITY
if not DEBUG:
    CSRF_COOKIE_SECURE = env("CSRF_COOKIE_SECURE")
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_SECONDS = env("SECURE_HSTS_SECONDS")
    SECURE_HSTS_PRELOAD = True
    SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT")
    SESSION_COOKIE_SECURE = env("SESSION_COOKIE_SECURE")

# DJANGO-ALLAUTH

AUTHENTICATION_BACKENDS = [
    # Needed to login by username in Django admin, regardless of `allauth`
    "django.contrib.auth.backends.ModelBackend",
    # `allauth` specific authentication methods, such as login by email
    "allauth.account.auth_backends.AuthenticationBackend",
]

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_CONFIRM_EMAIL_ON_GET = True
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_EMAIL_SUBJECT_PREFIX = "ORGANIZE IT! - "
ACCOUNT_DEFAULT_HTTP_PROTOCOL = env("ACCOUNT_DEFAULT_HTTP_PROTOCOL")
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_PRESERVE_USERNAME_CASING = False
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_FORMS = {"login": "accounts.forms.CustomLoginForm"}

# ALLAUTH SOCIALACCOUNT (Google)
# allauth 65.x reads the OAuth app from settings (no django.contrib.sites or DB
# SocialApp needed). Credentials live in the environment; see .env.example.
GOOGLE_OAUTH_CLIENT_ID = env("GOOGLE_OAUTH_CLIENT_ID", default="")
GOOGLE_OAUTH_CLIENT_SECRET = env("GOOGLE_OAUTH_CLIENT_SECRET", default="")

# Only register the provider when credentials are set, so the Google button
# hides itself on installs without OAuth configured instead of 500-ing.
SOCIALACCOUNT_PROVIDERS = {}
if GOOGLE_OAUTH_CLIENT_ID:
    SOCIALACCOUNT_PROVIDERS["google"] = {
        "APP": {
            "client_id": GOOGLE_OAUTH_CLIENT_ID,
            "secret": GOOGLE_OAUTH_CLIENT_SECRET,
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        # Trust Google's verified email so social sign-in skips the redundant
        # confirmation step required by ACCOUNT_EMAIL_VERIFICATION="mandatory".
        "VERIFIED_EMAIL": True,
    }
# Link a Google login to an existing email/password account with the same
# verified address, instead of erroring or creating a duplicate.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
# Skip allauth's unstyled "Continue with Google" interstitial: the daisyUI
# button is already an explicit action, so go straight to Google's consent.
SOCIALACCOUNT_LOGIN_ON_GET = True


# DJANGO CRISPY FORMS

CRISPY_ALLOWED_TEMPLATE_PACKS = "tailwind"
CRISPY_TEMPLATE_PACK = "tailwind"

# MAPBOX

MAPBOX_ACCESS_TOKEN = env("MAPBOX_ACCESS_TOKEN")

# DJANGO-Q
# Environment-specific configuration will be set below in respective sections

# DJANGO-TAILWIND-CLI

TAILWIND_CLI_SRC_CSS = "src/source.css"
TAILWIND_CLI_USE_DAISY_UI = True
TAILWIND_CLI_DAISY_UI_SOURCE = "plugin"

# I18N
LANGUAGES = (
    ("it", _("Italian")),
    ("en", _("English")),
)

LOCALE_PATHS = [
    BASE_DIR / "locale/",
]

# LOGGING
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "require_debug_false": {
            "()": "django.utils.log.RequireDebugFalse",
        },
    },
    "formatters": {
        "simple": {
            "format": "{levelname} {asctime:s} [{name}] {message}",
            "style": "{",
        },
        "verbose": {
            "format": "{levelname} {asctime:s} {name} {module}.py (line {lineno:d}) {funcName} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "task": {
            "level": "DEBUG",
            "class": "logging.FileHandler",
            "formatter": "simple",
            "filename": BASE_DIR / "tasks.log",
        },
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
    },
    "loggers": {
        "task": {
            "handlers": ["task"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

DATE_INPUT_FORMATS = [
    "%d/%m/%Y",  # Italiano: 25/12/2009
    "%m/%d/%Y",  # Inglese: 12/25/2009
    "%Y-%m-%d",  # ISO: 2009-12-25
]

GOOGLE_PLACES_API_KEY = env("GOOGLE_PLACES_API_KEY", default="")
UNSPLASH_ACCESS_KEY = env("UNSPLASH_ACCESS_KEY", default="")
STAY22_AID = env("STAY22_AID", default="")

# Telegram alerts for failed scheduled tasks (shared Coolify chat, hence the
# project-label prefix). No-op when token/chat id are empty.
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", default="")
TELEGRAM_PROJECT_LABEL = env("TELEGRAM_PROJECT_LABEL", default="organizeit")

# Fernet key used to encrypt BYOK AI credentials at rest (suggestions app)
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# Daily caps on AI suggestion generations that reach the provider (cache misses
# and Regenerate). Guards a shared key against a collaborator draining the trip
# author's provider quota (issue #378). Counted per executing user and per trip.
AI_GENERATION_DAILY_CAP_PER_USER = env.int(
    "AI_GENERATION_DAILY_CAP_PER_USER", default=20
)
AI_GENERATION_DAILY_CAP_PER_TRIP = env.int(
    "AI_GENERATION_DAILY_CAP_PER_TRIP", default=30
)

# DJANGO-DBBACKUP with Django Storages
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
    "dbbackup": {
        "BACKEND": "storages.backends.dropbox.DropboxStorage",
        "OPTIONS": {
            "app_key": env("DROPBOX_APP_KEY", default=""),
            "app_secret": env("DROPBOX_APP_SECRET", default=""),
            "oauth2_access_token": env("DROPBOX_OAUTH2_ACCESS_TOKEN", default=""),
            "oauth2_refresh_token": env("DROPBOX_OAUTH2_REFRESH_TOKEN", default=""),
            "root_path": env(
                "DBBACKUP_DROPBOX_FILE_PATH", default="/organize-it-backups/"
            ),
        },
    },
}

DBBACKUP_CLEANUP_KEEP = env.int("DBBACKUP_CLEANUP_KEEP", default=10)
DBBACKUP_CLEANUP_KEEP_MEDIA = env.int("DBBACKUP_CLEANUP_KEEP_MEDIA", default=10)

# DEVELOPMENT SPECIFIC SETTINGS
if ENVIRONMENT == "dev":
    DEBUG = True
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("EMAIL_HOST", default="localhost"),
                "port": env.int("EMAIL_PORT", default=1025),
                "use_tls": False,
            },
        },
    }
    DEFAULT_FROM_EMAIL = env(
        "DEFAULT_FROM_EMAIL",
        default="Organize It <noreply@localhost>",
    )
    INTERNAL_IPS = [
        "127.0.0.1",
    ]
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "ATOMIC_REQUESTS": True,
            "CONN_MAX_AGE": 0,  # Close connections after each request
            "OPTIONS": {
                "init_command": (
                    "PRAGMA foreign_keys=ON;"
                    "PRAGMA journal_mode = WAL;"
                    "PRAGMA synchronous = NORMAL;"
                    "PRAGMA busy_timeout = 5000;"
                    "PRAGMA temp_store = MEMORY;"
                    "PRAGMA mmap_size = 134217728;"
                    "PRAGMA journal_size_limit = 67108864;"
                    "PRAGMA cache_size = 2000;"
                ),
                "transaction_mode": "IMMEDIATE",
            },
        }
    }
    INSTALLED_APPS += [
        "django_browser_reload",
        "django_watchfiles",
        "django_crawl",
        "dj_spry",
    ]
    TAILWIND_CLI_SERVER_COMMAND = "dev"
    MIDDLEWARE.append("django_browser_reload.middleware.BrowserReloadMiddleware")

    # django-devbar: insert middleware right after SecurityMiddleware
    _security_idx = MIDDLEWARE.index("django.middleware.security.SecurityMiddleware")
    MIDDLEWARE.insert(_security_idx + 1, "django_devbar.DevBarMiddleware")

    # DJANGO-Q configuration for development
    Q_CLUSTER = {
        "name": "organize_it",
        "workers": env.int("Q_CLUSTER_WORKERS", default=4),
        "timeout": env.int("Q_CLUSTER_TIMEOUT", default=90),
        "retry": env.int("Q_CLUSTER_RETRY", default=120),
        "max_attempts": env.int("Q_CLUSTER_MAX_ATTEMPTS", default=3),
        "queue_limit": env.int("Q_CLUSTER_QUEUE_LIMIT", default=50),
        "bulk": 10,
        "orm": "default",  # Use Django ORM in development for simplicity
        "catch_up": False,
        "save_limit": 250,  # Keep last 250 successful tasks
        "error_reporter": {},
    }

# PRODUCTION SPECIFIC SETTINGS
elif ENVIRONMENT == "prod":
    DATABASES = {
        "default": {
            "ENGINE": env("SQL_ENGINE"),
            "NAME": env("SQL_DATABASE"),
            "USER": env("SQL_USER"),
            "PASSWORD": env("SQL_PASSWORD"),
            "HOST": env("SQL_HOST"),
            "PORT": env("SQL_PORT"),
            "CONN_MAX_AGE": 600,  # Keep connections alive for 10 min
            "CONN_HEALTH_CHECKS": True,  # Verify connection health before reuse
        }
    }

    # CSRF_TRUSTED_ORIGINS: list[str] = env("DJANGO_CSRF_TRUSTED_ORIGINS")
    CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS").split(",")

    # DJANGO_ANYMAIL
    MAILERS = {
        "default": {
            "BACKEND": "anymail.backends.mailgun.EmailBackend",
        },
    }
    DEFAULT_FROM_EMAIL = env(
        "DEFAULT_FROM_EMAIL",
        default="Organize It <info@mg.webbografico.com>",
    )
    ADMIN_EMAIL = env("ADMIN_EMAIL")

    ANYMAIL = {
        "MAILGUN_API_KEY": env("MAILGUN_API_KEY"),
        "MAILGUN_API_URL": env("MAILGUN_API_URL"),
        "MAILGUN_SENDER_DOMAIN": env("MAILGUN_SENDER_DOMAIN"),
    }

    # DJANGO-CLOUDINARY-STORAGE
    CLOUDINARY_STORAGE = {
        "CLOUDINARY_URL": env("CLOUDINARY_URL"),
    }

    # Override storages for production
    STORAGES["default"] = {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
    }
    STORAGES["staticfiles"] = {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    }

    # DJANGO-Q configuration for production (ORM broker)
    Q_CLUSTER = {
        "name": "organize_it",
        "workers": env.int("Q_CLUSTER_WORKERS", default=4),
        "timeout": env.int("Q_CLUSTER_TIMEOUT", default=90),
        "retry": env.int("Q_CLUSTER_RETRY", default=120),
        "max_attempts": env.int("Q_CLUSTER_MAX_ATTEMPTS", default=3),
        "queue_limit": env.int("Q_CLUSTER_QUEUE_LIMIT", default=50),
        "bulk": 10,
        "orm": "default",
        "catch_up": False,
        "save_limit": 250,
        "error_reporter": {},
    }

    # Redis cache configuration
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": f"redis://:{env('REDIS_PASSWORD', default='')}@{env('REDIS_HOST', default='localhost')}:{env.int('REDIS_PORT', default=6379)}/1",
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
            },
        }
    }
    SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"

# TESTING SPECIFIC SETTINGS
elif ENVIRONMENT == "test":
    # Force DEBUG off in tests: with DEBUG=True Django keeps every executed query
    # in connection.queries (per xdist worker), which grows unbounded across the
    # whole suite and saturates RAM. Set after the `if not DEBUG` security block
    # (line ~241) so it does not enable SSL redirect / secure cookies.
    DEBUG = False

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

    # Keep the PWA meta/registration rendered so it stays covered by tests.
    PWA_ENABLED = True

    PASSWORD_HASHERS = ("django.contrib.auth.hashers.MD5PasswordHasher",)

    # Fixed Fernet key so encrypted-field tests are deterministic
    FIELD_ENCRYPTION_KEY = "X96Gmf2WBHNi4IfGu474va9oI32nCcRONTmK9hLuoSc="

    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    }
    DEFAULT_FROM_EMAIL = "Organize It <noreply@test.local>"

    # DJANGO-Q configuration for testing (synchronous)
    Q_CLUSTER = {
        "name": "organize_it",
        "workers": 1,
        "sync": True,  # Run tasks synchronously in tests
        "timeout": 60,
        "retry": 120,
    }

    logging.disable()
