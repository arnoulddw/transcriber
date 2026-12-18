"""Settings every unit test needs before ``app`` is imported.

``app.config`` reads these at import time: it refuses to load without the
MySQL settings, and without SECRET_KEY it generates one and writes it to
runtime/secret_key in the checkout. Unit tests never connect to MySQL, so
placeholders are enough. Real values from the environment still win.
"""

import os

os.environ.setdefault("SECRET_KEY", "unit-test-secret")
os.environ.setdefault("MYSQL_USER", "test")
os.environ.setdefault("MYSQL_PASSWORD", "test")
os.environ.setdefault("MYSQL_DB", "test_db")
