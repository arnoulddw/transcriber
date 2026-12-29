# Installation

The fastest way to run Transcriber is the [quick start in the README](../README.md#quick-start). This page covers what happens under the hood, how to customise the install, and how to prepare it for a server.

- [Docker Compose (recommended)](#docker-compose-recommended)
- [Running on a server](#running-on-a-server)
- [Published Docker image](#published-docker-image)
- [Local development without Docker](#local-development-without-docker)
- [Updating](#updating)

## Docker Compose (recommended)

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with [Docker Compose](https://docs.docker.com/compose/install/) v2.24 or newer
- An API key for at least one provider (OpenAI, AssemblyAI, Google Gemini, or OpenRouter). You add it in the app after it starts.

### Start it

```bash
git clone https://github.com/arnoulddw/transcriber.git
cd transcriber
docker compose up -d --build
```

Open [http://localhost:5004](http://localhost:5004), then go to **Manage API Keys** to add a provider key and model (see [Configuration › Providers and models](configuration.md#providers-and-models)).

No `.env` file is needed. Without one, Transcriber uses these defaults:

| Setting | Default without `.env` |
|---|---|
| Mode | Personal mode, sign-in off. You can add a password in **User Settings > Access** |
| `SECRET_KEY` | Generated on first start and saved to `runtime/secret_key` |
| MySQL user / password / database | `transcriber` / `transcriber` / `transcriber` |
| MySQL access from the host | `127.0.0.1:3307` only |
| App port | `5004` |

To change anything, copy the example file and uncomment what you need:

```bash
cp .env.example .env
```

Then recreate the containers with `docker compose up -d`. See the [configuration reference](configuration.md) for every option.

### What Compose runs

Two containers:

| Service | Purpose |
|---|---|
| `mysql` | MySQL 8.4 LTS database. Data lives in the `mysql_data` Docker volume |
| `transcriber` | The whole app. On start it creates the schema, runs migrations, and seeds roles, languages, and the owner account. Then it runs two processes: the web app (Gunicorn) and the background worker for transcription, workflow, and title jobs. Retention cleanup runs every six hours as a thread inside the worker |

The worker runs outside Gunicorn, so restarting web workers never loses accepted jobs. Jobs are queued in MySQL and picked up again after a container restart. If either process stops, or the cleanup thread dies, the container exits and Docker restarts it.

Uploaded temporary files, logs, and runtime state (including the generated `secret_key`) are mounted from the `uploads/`, `logs/`, and `runtime/` folders in the repository.

### Everyday commands

```bash
docker compose ps
docker compose logs -f transcriber
docker compose down
```

Run retention cleanup once, for example when diagnosing retention behaviour:

```bash
docker compose exec transcriber flask cleanup-once
```

## Running on a server

The defaults are meant for a single machine. Before you make Transcriber reachable from the internet:

1. **Set a sign-in password.** Anyone who can reach an instance in personal mode without a password can use it. Set one in **User Settings > Access**, or set `ADMIN_PASSWORD` before the first start.
2. **Use your own database passwords.** Set `MYSQL_PASSWORD` and `MYSQL_ROOT_PASSWORD` in `.env` *before the first start*. MySQL stores them in its data volume when it initialises; changing them later requires an `ALTER USER` in MySQL as well.
3. **Keep the secret key.** Either back up `runtime/secret_key` or set `SECRET_KEY` explicitly (`openssl rand -hex 32`). It encrypts saved provider API keys; if it changes, those keys must be re-entered.
4. **Terminate TLS** in a reverse proxy in front of the app. Cookies are marked `Secure` automatically on HTTPS requests.
5. **Keep `.env` out of version control.**

If you already have a running install that relies on `runtime/secret_key`, moving to an explicit `SECRET_KEY` means copying the contents of that file into `.env`.

## Published Docker image

The image is published as [`arnoulddw/transcriber`](https://hub.docker.com/r/arnoulddw/transcriber). It needs a MySQL 8.4 database you provide. Like the Compose setup, one container runs the web app, the background worker, and retention cleanup.

```bash
docker run -d \
  --name transcriber \
  -e MYSQL_HOST=your-mysql-host \
  -e MYSQL_USER=transcriber \
  -e MYSQL_PASSWORD=change-me \
  -e MYSQL_DB=transcriber \
  -v transcriber-runtime:/app/runtime \
  -p 5004:5004 \
  arnoulddw/transcriber:latest
```

You can also pass `--env-file .env` instead of individual `-e` flags. Mount `/app/runtime` (as above) or set `SECRET_KEY`; otherwise a new key is generated each time the container is recreated.

Mount `/app/uploads` too if you want temporary uploads to survive the container being recreated.

### Running the worker or cleanup separately (advanced)

You only need this to scale the worker out or to supervise processes yourself. Set `START_EMBEDDED_WORKER=0` or `START_EMBEDDED_CLEANUP=0` on the app container, then run `flask worker --with-cleanup`, `flask worker`, or `flask cleanup-loop` (same image, same environment) in another container. It must share the app's database and uploads directory.

## Local development without Docker

See [Development](development.md#local-development).

## Updating

```bash
git pull
docker compose up -d --build
```

On start, the app applies any pending database migrations automatically.

### Upgrading MySQL 8.0 to 8.4

Compose now uses MySQL 8.4 LTS, because MySQL 8.0 reached end of life in April 2026. The first start on 8.4 upgrades the data in the `mysql_data` volume. **This cannot be undone:** MySQL 8.0 cannot open the volume afterwards, so make a backup first.

1. Before you run `git pull` or recreate the containers, stop the app and back up the database while MySQL 8.0 is still running:

   ```bash
   docker compose stop transcriber
   docker compose exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction --routines --triggers --databases "$MYSQL_DATABASE"' > transcriber-backup.sql
   ```

   Check that the last line of `transcriber-backup.sql` starts with `-- Dump completed`. Keep the file somewhere private: it contains your data.

2. Check how the database accounts sign in:

   ```bash
   docker compose exec mysql sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -e "SELECT user, host, plugin FROM mysql.user"'
   ```

   MySQL 8.4 turns off `mysql_native_password` by default. If an account you use has that plugin, switch it with `ALTER USER 'name'@'host' IDENTIFIED WITH caching_sha2_password BY 'password';` before upgrading. Accounts created by Compose on MySQL 8.0 already use `caching_sha2_password`.

3. Run the update commands above. Follow the upgrade with `docker compose logs -f mysql`. It can take a minute or more, and the app waits for it to finish. Do not stop the `mysql` container in the meantime.
