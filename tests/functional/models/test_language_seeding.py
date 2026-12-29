import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.database import get_cursor, get_db
from app.models import transcription_catalog

WORKERS = 4


def _execute(sql):
    get_cursor().execute(sql)
    get_db().commit()


@pytest.mark.parametrize("languages_table_starts_empty", [True, False])
def test_concurrent_seeding_does_not_deadlock(app, clean_db, languages_table_starts_empty):
    with app.app_context():
        transcription_catalog.seed_from_config()
        expected = transcription_catalog.get_active_languages()

    barrier = threading.Barrier(WORKERS)

    def seed_and_read(_index):
        with app.app_context():
            get_db()
            barrier.wait(timeout=10)
            transcription_catalog.seed_from_config()
            return transcription_catalog.get_active_languages()

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        for _round in range(10):
            if languages_table_starts_empty:
                with app.app_context():
                    _execute("TRUNCATE TABLE transcription_languages_catalog")
            for languages in executor.map(seed_and_read, range(WORKERS)):
                assert languages == expected


def test_seeding_restores_the_configured_default(app, clean_db):
    with app.app_context():
        transcription_catalog.seed_from_config()
        _execute(
            "UPDATE transcription_languages_catalog "
            "SET is_default = (code <> '%s')" % app.config["DEFAULT_LANGUAGE"]
        )

        transcription_catalog.seed_from_config()

        defaults = [
            language["code"]
            for language in transcription_catalog.get_active_languages()
            if language["is_default"]
        ]
        assert defaults == [app.config["DEFAULT_LANGUAGE"]]


def test_reading_models_without_any_registered_leaves_languages_alone(app, clean_db):
    with app.app_context():
        transcription_catalog.seed_from_config()
        _execute("TRUNCATE TABLE transcription_models_catalog")
        _execute("UPDATE transcription_languages_catalog SET display_name = 'unchanged'")

        assert transcription_catalog.get_active_models() == []
        assert transcription_catalog.get_all_active_models() == []

        names = {
            language["display_name"]
            for language in transcription_catalog.get_active_languages()
        }
        assert names == {"unchanged"}
