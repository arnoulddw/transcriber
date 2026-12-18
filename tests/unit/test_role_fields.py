"""Role fields come from one list in app.models.role; these tests keep the
form, the admin route and the permission helpers in step with it."""

import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MYSQL_USER", "test")
os.environ.setdefault("MYSQL_PASSWORD", "test")
os.environ.setdefault("MYSQL_DB", "test_db")

from flask import Flask
from flask_babel import Babel

from app.admin_panel.routes import _role_data_from_form
from app.forms import AdminRoleForm
from app.models import role as role_model
from app.models.role import Role


def _form_app():
    app = Flask(__name__)
    app.config.update(SECRET_KEY="test-secret", WTF_CSRF_ENABLED=False)
    Babel(app)
    return app


def test_admin_role_form_has_a_field_for_every_role_column():
    app = _form_app()
    with app.test_request_context(method="POST", data={"name": "editors"}):
        form = AdminRoleForm()
        missing = [field for field in role_model.ROLE_SETTING_FIELDS if field not in form]
    assert missing == []


def test_role_data_from_form_collects_every_role_column():
    app = _form_app()
    with app.test_request_context(
        method="POST",
        data={"name": "editors", "description": "d", "allow_workflows": "y", "limit_daily_cost": "1.5"},
    ):
        data = _role_data_from_form(AdminRoleForm())
    assert set(data) == {"name", "description", *role_model.ROLE_SETTING_FIELDS}
    assert data["allow_workflows"] is True
    assert data["access_admin_panel"] is False
    assert data["limit_daily_cost"] == 1.5
    assert data["limit_daily_minutes"] == 0
    assert data["default_workflow_model"] is None


def test_legacy_model_flags_imply_the_provider_permission():
    role = Role(id=1, name="legacy", use_api_openai_whisper=1, use_api_google_gemini=0)
    assert role.use_api_openai is True
    assert role.use_api_google is False


def test_explicit_provider_permission_wins_over_legacy_flags():
    role = Role(id=1, name="explicit", use_api_openai=0, use_api_openai_whisper=1)
    assert role.use_api_openai is False


def test_permission_flags_resolve_legacy_names_like_has_permission():
    role = Role(id=1, name="google", use_api_google=1, use_api_google_gemini=0)
    flags = role.permission_flags()
    assert set(flags) == set(role_model.BOOLEAN_FIELDS)
    assert flags["use_api_google_gemini"] is True
    assert flags == {field: role.has_permission(field) for field in role_model.BOOLEAN_FIELDS}


def test_usage_limits_lists_only_period_limits():
    role = Role(id=1, name="limits", limit_monthly_cost=2.5, max_history_items=9)
    limits = role.usage_limits()
    assert limits["limit_monthly_cost"] == 2.5
    assert "max_history_items" not in limits
    assert all(name.startswith("limit_") for name in limits)
    assert len(limits) == 12


def test_download_permission_defaults_on():
    assert Role(id=1, name="defaults").allow_download_transcript is True
