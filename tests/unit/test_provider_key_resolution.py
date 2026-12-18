"""One rule decides which key pays for a transcription or live call."""

import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MYSQL_USER", "test")
os.environ.setdefault("MYSQL_PASSWORD", "test")
os.environ.setdefault("MYSQL_DB", "test_db")

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from flask import Flask
from flask_babel import Babel

from app.services import access_service, user_service

USER = SimpleNamespace(id=7)


@pytest.fixture
def app():
    app = Flask(__name__)
    app.config.update(SECRET_KEY="test-secret", OPENAI_API_KEY="env-openai-key")
    Babel(app)
    return app


@pytest.fixture
def keys(monkeypatch):
    """Patch the saved-key lookups; tests set return values."""
    own = MagicMock(return_value=None)
    admin = MagicMock(return_value=None)
    monkeypatch.setattr(user_service, "get_decrypted_api_key", own)
    monkeypatch.setattr(user_service, "get_admin_decrypted_api_key", admin)
    return SimpleNamespace(own=own, admin=admin)


def _mode(monkeypatch, *, team: bool, manages_keys: bool = False):
    monkeypatch.setattr(access_service, "is_team_mode", lambda: team)
    monkeypatch.setattr(user_service, "check_permission", lambda user, name: manages_keys)


def test_own_saved_key_wins(app, keys, monkeypatch):
    _mode(monkeypatch, team=True, manages_keys=True)
    keys.own.return_value = "own-key"
    with app.app_context():
        assert user_service.resolve_provider_api_key(USER, "openai", "whisper-1") == "own-key"
    keys.own.assert_called_once_with(7, "openai", "whisper-1")


def test_personal_mode_falls_back_to_env_key(app, keys, monkeypatch):
    _mode(monkeypatch, team=False)
    with app.app_context():
        assert user_service.resolve_provider_api_key(USER, "openai") == "env-openai-key"
    keys.admin.assert_not_called()


def test_team_user_who_manages_keys_must_save_one(app, keys, monkeypatch):
    _mode(monkeypatch, team=True, manages_keys=True)
    with app.app_context(), pytest.raises(user_service.MissingApiKeyError):
        user_service.resolve_provider_api_key(USER, "openai")
    keys.admin.assert_not_called()


def test_team_user_without_key_management_uses_admin_model_key(app, keys, monkeypatch):
    _mode(monkeypatch, team=True, manages_keys=False)
    keys.admin.return_value = "admin-key"
    with app.app_context():
        assert user_service.resolve_provider_api_key(USER, "openai", "whisper-1") == "admin-key"
    keys.admin.assert_called_once_with("openai", "whisper-1")


def test_team_user_without_admin_key_falls_back_to_env_key(app, keys, monkeypatch):
    _mode(monkeypatch, team=True, manages_keys=False)
    with app.app_context():
        assert user_service.resolve_provider_api_key(USER, "openai") == "env-openai-key"


def test_no_key_anywhere_raises(app, keys, monkeypatch):
    _mode(monkeypatch, team=False)
    with app.app_context(), pytest.raises(user_service.MissingApiKeyError):
        user_service.resolve_provider_api_key(USER, "gemini")


def test_undecryptable_saved_key_is_not_replaced_by_another_key(app, keys, monkeypatch):
    _mode(monkeypatch, team=False)
    keys.own.side_effect = user_service.ApiKeyDecryptionError("broken")
    with app.app_context(), pytest.raises(user_service.ApiKeyDecryptionError):
        user_service.resolve_provider_api_key(USER, "openai")


def test_merge_env_provider_keys_marks_env_providers_available(app):
    with app.app_context():
        merged = access_service.merge_env_provider_keys({"gemini": True})
    assert merged == {"openai": True, "assemblyai": False, "gemini": True, "openrouter": False}
