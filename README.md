# haruna-api-2025

## About

This application is the back-end API for the HarunaDB project.
It provides a small amount of functionality that should or can only run on the server to support the project's needs.

The application's namesake is derived from the
battleship [Haruna](https://en.wikipedia.org/wiki/Japanese_battleship_Haruna).

## Project specification

- FastAPI
- Supabase
- PostgreSQL via SQLModel, SQLAlchemy, and asyncpg

## System requirement

- Python 3.14
- uv package and project manager
- Docker

## Project setup for development

### Create a virtual environment

```shell
uv venv
```

### Install dependencies using uv

```shell
uv sync
```

### Set up environment variablesSet up environment variables

- Copy the example environment file using:

```shell
cp .env.example .env
```

- Edit `.env` and fill in your configuration values

`LOG_LEVEL` sets the level of the `app` logger. Use `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. The default is `INFO`. You can leave it out of `.env`.

The API writes its log lines to stderr. `fly logs` shows those lines. Fly.io does not need a new secret for logging.

A FastAPI-built feature dependency takes its feature-specific `<Name>LoggerDep` from `app/features/<feature>/logger.py`. For example, `AuthenticationLoggerDep` injects `app.auth`. Port constructors use `Annotated[logging.Logger, Depends(logger_dependency(name))]` directly. Middleware and startup call `get_logger("auth")` directly.

For direct PostgreSQL access, configure `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `DB_SCHEMA`.
The asynchronous connection settings support Supabase's connection pooler as well as a direct database host. Keep the
password in server-side environment configuration and use a least-privilege database role where practical. The role
needs privileges for every table the API queries, including `SELECT` on `medias` and `SELECT`, `INSERT`, and `DELETE`
on `translation_histories`. Supabase authentication and object storage continue to use the Supabase client; server-side
relational queries use SQLModel.

Pooled connections are recycled after `DB_POOL_RECYCLE_SECONDS` (default 300) so a socket left idle overnight is not
reused. `DB_COMMAND_TIMEOUT_SECONDS` (default 10) is asyncpg's per-command timeout and limits how long `pool_pre_ping`
waits on a dead socket. `DB_CONNECT_TIMEOUT_SECONDS` (default 10) limits how long opening a connection may take. Leave
them unset to use the defaults. Fly.io does not need a new secret for these values.

Postgres `statement_timeout` is not sent. asyncpg `server_settings` are startup parameters, and Supavisor or PgBouncer
in transaction mode can reject untracked ones such as `statement_timeout`. The client-side command timeout is the bound
that works through the pooler. TCP keepalives are not enabled: asyncpg's `connect()` has no keepalive argument, and
setting socket options on the private transport is not used.

`SLOW_REQUEST_THRESHOLD_MS` (default 5000) logs a warning only for a request whose `duration_ms` exceeds that value.
Leave it unset to use the default. No Fly secret is required.

SQLModel table models describe the existing schema. This application does not manage migrations or create hosted
tables at startup.

`SUPABASE_SERVICE_ROLE_KEY` may be a secret key (`sb_secret_...`) or a legacy JWT `service_role` key. A secret key is sent only in the `apikey` header. A legacy JWT key is also sent as `Authorization: Bearer`.

Protected routes verify the caller's Supabase access token in the API process. Public keys are loaded from
`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`. Only ES256 and RS256 access tokens are accepted. Verification
accepts a token until it expires and does not see a ban, deletion, or sign-out that happens earlier.
`User.created_at` comes from a `created_at` claim when the token has one, and otherwise from the token's
issued-at time. Callers use `user.id`.

### Running the Development Server

```shell
uvicorn app.main:app --reload
```

- The API will be available at: `http://localhost:8000`
- The `--reload` flag enables auto-restart when code changes are detected
- All changes to Python files in the `app/` directory will trigger an automatic reload
- Check the console output for any startup errors or warnings

## Code quality

```shell
ruff format
```

## Application tests

Tests run in memory. They do not read `.env`, call Supabase, call the AI service, connect to PostgreSQL, or open a network connection. SQLModel records use a fresh in-memory async SQLite database, while Supabase Auth, object storage, and AI responses use in-memory fakes. Rules are in [Application tests](doc/conventions-and-standards/application-tests.md).

```shell
uv run pytest
uv run pytest tests/features/media
uv run pytest --cov=app --cov-report=term-missing --cov-report=html --cov-report=lcov
```

Coverage is written to `coverage/` and is not a merge gate.

## Deploying to Fly.io

This project is ready to run on Fly.io using the included `Dockerfile` and `fly.toml`.

### Prerequisites

- Install Fly CLI: https://fly.io/docs/hands-on/install-flyctl/
- Have a Fly.io account and be logged in: `fly auth login`

### Deploy

- (Optional) Configure secrets (for any env values you need): `fly secrets set KEY=value OTHER=value`
- From the project root, run: `fly deploy`
- Open the app in your browser: `fly open`

### Notes:

- The service listens on internal port 8000 (mapped to 80/443 externally). `PORT=8000` is set in `fly.toml` and the
  scontainer.
- The app uses `pydantic-settings`; environment variables can override defaults in `app/core/config.py`.
- Logs go to stderr at `INFO` unless you set `LOG_LEVEL`. You do not need a new Fly secret.
- Scale memory/CPU (example): `fly scale vm shared-cpu-1x --memory 256`
- Set min/max machines via `fly scale count` or adjust autoscaling in `fly.toml`.

## Local build/run

- Build: `docker build -t haruna-api-2025 .`
- Run: `docker run -p 8000:8000 haruna-api-2025`
- The app will be available at: `http://localhost:8000/`

## Conventions and standards

- [Coding](./doc/conventions-and-standards/coding.md)
- [RESTful API](./doc/conventions-and-standards/restful-api.md)
- [Security](./doc/conventions-and-standards/security.md)
- [Git](./doc/conventions-and-standards/git.md)
- [Application tests](./doc/conventions-and-standards/application-tests.md)

## Design and decision documentation

Documentation for design and decision reasoning is available in the [doc/design-and-decision](doc/design-and-decision)
directory.