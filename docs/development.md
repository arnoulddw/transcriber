# Development

- [Local development](#local-development)
- [CLI commands](#cli-commands)
- [Running tests](#running-tests)

## Local development

Python 3.11, Node.js 22, MySQL 8.4, and FFmpeg match the container and CI environments.

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
npm ci
export FLASK_APP=app
flask bootstrap
npm run build:css:prod
flask run --host=0.0.0.0 --port=5004
```

Outside Docker Compose, set the MySQL variables in `.env` for your local database (`MYSQL_HOST=localhost`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`). The MySQL started by Compose is reachable at `127.0.0.1:3307` with the [default credentials](configuration.md#database).

For CSS development, run `npm run build:css:dev` in a second terminal.

Python dependencies: add direct dependencies to `requirements.in`, then regenerate the pinned lock with `uv pip compile requirements.in --python-version 3.11 -o requirements.txt`. The image and CI install `requirements.txt`.

To run the containers with your local source instead of the code built into the image, add the development file: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d`. It mounts `./app` and `./tests` into the app container, so code changes apply after a restart without a rebuild.

## CLI commands

On start, the bootstrap step creates the schema on an empty database, runs migrations, seeds default roles and languages, and creates the owner account. The background worker recovers work that a stopped worker left behind. You can also run each step by hand:

```bash
export FLASK_APP=app
flask init-db
flask create-roles
flask create-admin
flask db-migrate
flask cleanup-once
flask bootstrap
```

`flask worker` runs the background job worker; `flask worker --with-cleanup` also runs retention cleanup every six hours in a thread of that process, which is what the container starts next to Gunicorn (see `docker-entrypoint.sh`). `flask cleanup-loop` runs cleanup on its own. With `flask run` locally, start `flask worker` in another terminal to process jobs. `flask reset-owner-password` sets a new owner password.

## Running tests

JavaScript tests:

```bash
npm ci
npm run test:js
```

Python unit tests need no database or settings:

```bash
venv/bin/pytest tests/unit
```

The functional tests in `tests/functional` run against a dedicated MySQL test container. Start the main stack first (the test container joins its network):

```bash
docker compose -f tests/docker-compose.test.yml up -d
```

```bash
env MYSQL_HOST=127.0.0.1 MYSQL_PORT=3308 MYSQL_USER=test MYSQL_PASSWORD=test MYSQL_DB=test_db \
    MYSQL_TEST_HOST=127.0.0.1 MYSQL_TEST_PORT=3308 MYSQL_TEST_USER=test MYSQL_TEST_PASSWORD=test MYSQL_TEST_DB=test_db \
    venv/bin/pytest -q
```

```bash
docker compose -f tests/docker-compose.test.yml down
```

See [`tests/README.md`](../tests/README.md) for the container-based test workflow and fixture conventions.
