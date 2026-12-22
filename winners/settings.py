import os
from pathlib import Path
from decouple import config
import logging
import dj_database_url
import cloudinary_storage
import cloudinary


# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Create logs directory if it doesn't exist
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(parents=True, exist_ok=True)

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = config('SECRET_KEY')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = config('DEBUG')

ALLOWED_HOSTS = ['.onrender.com',
                 'localhost',
                 '127.0.0.1',
                 'www.winnerscosmetics.com',
                 'winnerscosmetics.com']

BASE_URL = config('BASE_URL', default='https://winnerscosmetics.com')
                 

# Application definition
INSTALLED_APPS = [
    'unfold',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'cloudinary_storage',
    'django.contrib.staticfiles',
    'cloudinary',
    
    # Third party apps
    'rest_framework',
    'crispy_forms',
    'crispy_bootstrap5',
    'django_extensions',
    'django_cleanup',
    #'import_export',
    'django_filters',
    'widget_tweaks',
    
    # Local apps
    'core',
    'pos',
    'inventory',
    'analytics',
    'shop',
]

UNFOLD = {
    'SITE_TITLE': 'Winners Cosmetics Admin',
    'SITE_HEADER': 'Winners Cosmetics Management System',
    'DASHBOARD_CALLBACK': 'analytics.dashboard_data.admin_dashboard_callback',
}

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.permissions.RoleRequiredMiddleware',  # Role-based access control
]

ROOT_URLCONF = 'winners.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.notifications',
            ],
        },
    },
]

WSGI_APPLICATION = 'winners.wsgi.application'

# Database configuration
DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL:
    # Production - PostgreSQL on Render
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
else:
    # Local development - SQLite
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Africa/Nairobi'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'


MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Cloudinary settings for production media storage
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME'),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY'),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET'),
}

# --- CONFIGURE SDK ---
cloudinary.config(
    cloud_name=CLOUDINARY_STORAGE['CLOUD_NAME'],
    api_key=CLOUDINARY_STORAGE['API_KEY'],
    api_secret=CLOUDINARY_STORAGE['API_SECRET'],
    secure=True
)


# Use Cloudinary for media files in production
if not DEBUG:
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    CLOUDINARY_URL = config('CLOUDINARY_URL', default=None)
    if CLOUDINARY_URL:
        cloudinary.config(cloudinary_url=CLOUDINARY_URL)


# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Login/Logout URLs
LOGIN_REDIRECT_URL = 'dashboard'
LOGIN_URL = 'login'
LOGOUT_REDIRECT_URL = 'login'

# Crispy Forms
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# Email Configuration (Optional - console backend is safest for local development)
EMAIL_BACKEND = config('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = config('EMAIL_HOST', default='')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
EMAIL_TIMEOUT = config('EMAIL_TIMEOUT', default=10, cast=int)
DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default=EMAIL_HOST_USER or 'winnerscosmeticske@gmail.com')
ADMIN_EMAILS = [email.strip() for email in config('ADMIN_EMAILS', default='').split(',') if email.strip()]

# Logging Configuration
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': LOG_DIR / 'winners.log',
            'formatter': 'verbose',
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
        'error_file': {
            'level': 'ERROR',
            'class': 'logging.FileHandler',
            'filename': LOG_DIR / 'error.log',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True,
        },
        'django.request': {
            'handlers': ['error_file'],
            'level': 'ERROR',
            'propagate': False,
        },
        'core': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True,
        },
        'pos': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}

# Custom context processor
from django.contrib.messages import constants as messages
MESSAGE_TAGS = {
    messages.DEBUG: 'secondary',
    messages.INFO: 'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR: 'danger',
}

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True


# M-Pesa Configuration
#MPESA_ENVIRONMENT = config('MPESA_ENVIRONMENT')  # 'sandbox' or 'production'

# Sandbox Credentials (for testing)
#MPESA_CONSUMER_KEY = config('MPESA_CONSUMER_KEY')
#MPESA_CONSUMER_SECRET = config('MPESA_CONSUMER_SECRET')
#MPESA_SHORTCODE = config('MPESA_SHORTCODE')  # Sandbox: 174379
#MPESA_PASSKEY = config('MPESA_PASSKEY')

# Production Credentials (update for production)
# MPESA_CONSUMER_KEY = config('MPESA_CONSUMER_KEY_PROD', default='')
# MPESA_CONSUMER_SECRET = config('MPESA_CONSUMER_SECRET_PROD', default='')
# MPESA_SHORTCODE = config('MPESA_SHORTCODE_PROD', default='')
# MPESA_PASSKEY = config('MPESA_PASSKEY_PROD', default='')

# Initiator Credentials (for B2C, Reversal, etc.)
#MPESA_INITIATOR_NAME = config('MPESA_INITIATOR_NAME', default='winners')
#MPESA_INITIATOR_PASSWORD = config('MPESA_INITIATOR_PASSWORD', default='Onsare@674472')
#MPESA_CERTIFICATE_PATH = config('MPESA_CERTIFICATE_PATH', default='')

# Callback URLs (will be auto-generated)
#BASE_URL = config('BASE_URL', default='https://winners-gbaz.onrender.com')

# Transaction Settings
#MPESA_MAX_AMOUNT = 150000  # Maximum amount per transaction
#MPESA_MIN_AMOUNT = 1       # Minimum amount per transaction
#MPESA_TRANSACTION_FEE_PERCENTAGE = 0.01  # 1% transaction fee estimate

# Security
#MPESA_CALLBACK_SECRET = config('MPESA_CALLBACK_SECRET')


# Paystack Configuration
PAYSTACK_PUBLIC_KEY = config('PAYSTACK_PUBLIC_KEY')
PAYSTACK_SECRET_KEY = config('PAYSTACK_SECRET_KEY')

# Paystack Settings
PAYSTACK_BASE_URL = 'https://api.paystack.co'
PAYSTACK_MAX_AMOUNT = 50000000  # Maximum amount in Kobo (50 million Ksh)
PAYSTACK_MIN_AMOUNT = 100       # Minimum amount in Kobo (100 Ksh)

# Paystack Logging
LOGGING['loggers']['paystack'] = {
    'handlers': ['file', 'console'],
    'level': 'INFO',
    'propagate': True,
}

