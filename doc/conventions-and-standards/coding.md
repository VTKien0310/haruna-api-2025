# **CODING CONVENTIONS AND STANDARDS**

# **Python**

- Code format:

| Format                                     | Lint                                 | Note                           |
|:-------------------------------------------|:-------------------------------------|:-------------------------------|
| [PEP 8](https://peps.python.org/pep-0008/) | [Ruff](https://docs.astral.sh/ruff/) | `ruff format` and `ruff check` |

- Must run `ruff format` and `ruff check` inside `.venv` after Python changes
- Must use snake_case for modules, functions, variables, and methods; PascalCase for classes; and
  SCREAMING_SNAKE_CASE for settings fields that mirror environment variables. _Ex: `SUPABASE_URL`, `AI_API_KEY` in
  `app/core/config.py`_
- Must name files after their role:
  `*_service.py`, `*_reader.py`, `*_writer.py`, `*_request.py`, `*_entity.py`, `*_guard.py`, `*_router.py`
- Must use strong typing on function signatures and attributes. Avoid `Any` unless there is a clear reason
- Must use `"` for strings. `ruff format` enforces this
- Must prefix private instance attributes and methods with `__` (_ex: `self.__supabase`, `__create_thumbnail`_) and
  module-private functions with `_` (_ex: `_get_user_from_supabase_token`, `_get_supabase_client`_)

# **Conventions**

- Must keep the HTTP, feature, port, and core layers separate:
    - `app/http/routers/` — thin routers: parse the request, delegate, and return a plain value. Register each prefixed
      `APIRouter` in `api_router_registry` (`app/http/routers/__init__.py`); `bootstrap_application` mounts them under
      `settings.API_PREFIX` (`/api`). Use `app_router_registry` for top-level routes that mount at the root (for
      example liveness checks)
    - `app/http/middlewares/` — HTTP middleware. Export each middleware class and register it in
      `middleware_registry` (`app/http/middlewares/__init__.py`) for `bootstrap_application` to apply
    - `app/features/` — domain logic, one package per feature (`auth`, `media`, `translation`), using `data/`,
      `entities/`, `guards/`, `requests/`, and `services/` as needed
    - `app/ports/` — adapters for external services (`SupabasePort`, `AiApiPort`). A port's `concerns/` package
      holds helpers used only inside that port
    - `app/database/` — SQLModel table models and asynchronous PostgreSQL session and transaction management
    - `app/core/` — settings, bootstrap, logging, `AppException`, response wrapping, and shared HTTP clients
- Must take loggers from `get_logger` in `app.core`. `get_logger("auth")` is the logger `app.auth`. A FastAPI-built
  feature dependency uses its feature's `<Name>LoggerDep` from `app/features/<feature>/logger.py`, such as
  `AuthenticationLoggerDep`. Port constructors use `Annotated[logging.Logger, Depends(logger_dependency(name))]` directly. Tests replace
  a logger through `app.dependency_overrides[logger_dependency(name)]`. `_configure_logging_on_import` runs when the
  logging module is imported. `apply_log_level_for_application` runs when the app is built. Do not add a handler in a
  feature, port, or middleware. Middleware, the unhandled-exception handler, lifespan, `log_startup`, and httpx event
  hooks call `get_logger` directly because FastAPI does not inject their arguments. Handlers are attached only inside
  `_configure_logging`. Never log passwords, access tokens, authorization headers, service keys, or other secrets
- Must implement services, readers, and writers as classes with `handle()`. Inject dependencies in `__init__` and
  export a `*Dep = Annotated[T, Depends()]` alias. _Ex: `FindMediaByIdReader`_
- Direct-database services inject `DbSessionManagerDep`. Use `.session()` for reads and `.transaction()` for atomic
  work. Pass the same `AsyncSession` to every reader and writer participating in the operation; do not nest independent
  sessions. The transaction commits on successful exit and rolls back on exception
- Direct-database writers use `flush()` and do not call `commit()`. Transaction ownership belongs to the service.
  Object-storage side effects are separate operations and are not rolled back by a database transaction
- SQLModel `table=True` models live in `app/database/models.py` and describe the existing schema. Do not add Alembic or
  run `create_all()` outside isolated tests. Keep feature dataclasses as domain/API entities and map database records to
  them in the data layer
- Must implement guards as private FastAPI dependencies. Export `AuthenticatedGuardDep` and
  `CurrentAuthenticatedUserDep`. Protected routers set `dependencies=[AuthenticatedGuardDep]`
- Must use Pydantic `BaseModel` request DTOs with `Field` constraints. _Ex: `CreateThumbnailRequest`,
  `TranslateRequest`_
- Must use `@dataclass` for domain models, with a factory such as `from_db_record` or `from_verified_access_token`.
  _Ex: `Media`, `User`, `TranslationHistory`_. Keep related enums beside the model. _Ex: `MediaType`, `AiRequestRole`_
- Must re-export public names from each package `__init__.py` (`from .module import Name as Name`) and import
  from the package rather than a deep module path
- Must use lowercase path segments under `/api`. Path parameters use snake_case. A multi-word segment uses `-`. _Ex:
  `/medias/{media_id}/thumbnails`, `/translation/translate`_
- Must give variables, functions, and classes easy-to-understand names. A long but clear name is better than a
  short but ambiguous one
- Must document application setup, environment configuration, and dependencies in the project README
- Should prefer a conditional expression over `if`/`else` for short, simple logic. _Ex: `value if condition else other`_
- Should prefer guard clauses that return or raise early over deeply nested `if` blocks. _Ex: language checks in
  `TranslateService.handle`_
- Must raise `AppException(status_code, code, message)` for domain failures. Handlers in `app/core/error.py` and
  `_WrapResponseMiddleware` wrap the result. Success is `{"ok": 1, "content": ...}`. Failure is
  `{"ok": 0, "content": {"error": ...}}`. Routers return the inner value and do not wrap it themselves
- Must use `BinaryFlag` from `app.core` for boolean response fields, not `bool`. Python values stay boolean; JSON output
  uses `1`/`0`. _Ex:

  ```python
  from app.core import BinaryFlag
  from pydantic import BaseModel

  class ExampleResponse(BaseModel):
      enabled: BinaryFlag
  ```
