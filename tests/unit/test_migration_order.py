"""Migration files run in date-then-sequence order."""

import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MYSQL_USER", "test")
os.environ.setdefault("MYSQL_PASSWORD", "test")
os.environ.setdefault("MYSQL_DB", "test_db")

from pathlib import Path

import pytest

import app  # noqa: F401  # load the app package first, as the CLI does (it imports the runner)
from migrations.runner import migration_sort_key

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def test_existing_migrations_keep_their_order():
    files = [p.name for p in MIGRATIONS_DIR.glob("V*.py")]
    # Installed databases already applied these in plain name order; the
    # numeric key must not reorder them.
    assert sorted(files, key=migration_sort_key) == sorted(files)


def test_sequence_numbers_sort_as_integers():
    names = ["V20270101_10__b.py", "V20270101_2__a.py", "V20261231_99__z.py"]
    assert sorted(names, key=migration_sort_key) == [
        "V20261231_99__z.py",
        "V20270101_2__a.py",
        "V20270101_10__b.py",
    ]


def test_every_migration_has_a_unique_version():
    versions = [p.name.split("__")[0] for p in MIGRATIONS_DIR.glob("V*.py")]
    assert len(versions) == len(set(versions))


@pytest.mark.parametrize("name", ["V2027_1__short_date.py", "V20270101-1__dash.py", "V20270101_1_single.py"])
def test_malformed_names_are_rejected(name):
    with pytest.raises(ValueError):
        migration_sort_key(name)
