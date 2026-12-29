"""Passwords over bcrypt's 72-byte limit must keep working."""
import pytest
from flask import Flask

from app.extensions import bcrypt

# Made by bcrypt 4.3.0, which silently ignored everything past byte 72.
BCRYPT_4_HASHES = [
    ("a" * 80, "$2b$04$K1cerAQ9z5L33EC4I.zc/.BXJWR8jEtPVBEhH46z4i91bOtqzwI2m"),
    ("é" * 40, "$2b$04$Z3eZzlyjVl/DSiIABXbENOaBjlxj4bIMzWbLD2aXqtf80nJvTd3U6"),  # 80 bytes
]


@pytest.fixture(autouse=True)
def app_context():
    app = Flask(__name__)
    app.config["BCRYPT_LOG_ROUNDS"] = 4
    bcrypt.init_app(app)
    with app.app_context():
        yield


@pytest.mark.parametrize("password, old_hash", BCRYPT_4_HASHES)
def test_hashes_from_bcrypt_4_still_verify(password, old_hash):
    assert bcrypt.check_password_hash(old_hash, password)
    assert not bcrypt.check_password_hash(old_hash, "wrong" + password)


def test_long_password_can_be_set_and_used():
    password = "correct horse battery staple " * 4
    assert bcrypt.check_password_hash(bcrypt.generate_password_hash(password, 4), password)
