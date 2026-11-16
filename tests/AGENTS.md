# Test Suite Agent Guide (tests/)

Rules for working in `tests/` only. The repo-root `AGENTS.md` governs
everything else; this file adds test-specific conventions and records
decisions made while building the suite. Where they conflict on a
test-specific point, this file wins.

## Overview

Pytest suite for the NISER Tracker Flask app. Built from zero against the
canonical harness in root `AGENTS.md` §11.1. Coverage gate target is
root `AGENTS.md` §11.2 (100% branch of `app`, `database_tables`, `forms`,
`workflow_viewer`, `batch_sensor_qc`, `routes`, `utilities`, excluding
`rhapi.py`, `format_py4db/`, `migrations/`). The gate is **not yet met** —
`--cov-fail-under` stays out of `pyproject.toml` addopts until it is; do
not add it prematurely.

## Commands

- Full suite: `python -m pytest tests -q` (~4 min; 430+ tests)
- Coverage: `python -m pytest tests -q --cov=app --cov=database_tables
  --cov=forms --cov=workflow_viewer --cov=batch_sensor_qc --cov=routes
  --cov=utilities --cov-branch --cov-report=term-missing`
- Lint: `black tests/` then `flake8 tests/ --extend-ignore=E501,W503,E203,E402`
  (E203 black-generated; E402 in conftest because sys.path insert precedes
  `import app` by design; E501 required by repo style)
- One test: `python -m pytest tests/test_X.py::test_y -q`

## Conventions

- **Fixtures over setup**: use `app_env`/`client`/`auth_client`/`ghost_login`
  from `conftest.py`; never create your own app or engine.
- **Seeding**: use `tests/factories.py` (`seed_parents` builds the
  User→DateTime/THD→Station→MRC chain most FK parents hang off). Pass
  *ids* between app contexts, never ORM instances (sessions detach).
- **File uploads**: in-memory `io.BytesIO` + `werkzeug FileStorage` tuples.
  Fixture CWD isolation guarantees repo `DATABASE/UPLOADS` is never touched —
  verify with `git status` showing no tracked-file changes after a run.
- **External boundaries**: `RhApi` is monkeypatched on `batch_sensor_qc`;
  `format_py4db.*` lazy imports inside route handlers are satisfied by
  `monkeypatch.setitem(sys.modules, "format_py4db.<mod>", stub)`.
- **Current-behavior tests**: bugs from root AGENTS.md §12 are asserted as
  they behave today (often `pytest.raises(...)` with a docstring citing the
  gotcha). Never "fix" a test to make buggy code pass; fix the code or keep
  the failure documented.
- **Timestamp/lock isolation**: potato lock files must be monkeypatched to
  tmp (`sdb.LOCK_FILE_PATH`, `app.RESET_LOCK_FILE_PATH`); never touch `/tmp`
  lock files from another run.
- Naming: `test_<module>.py` for one production module; numbered suffixes
  (`...2.py`, `...3.py`) when one module needed multiple waves — group by
  production module, not by test type.

## Gotchas

- **Conftest import order is load-bearing**: `sys.path.insert` +
  `os.chdir(REPO_ROOT)` must precede `import app`. Do not reorder or "clean"
  the E402s.
- **`app.root_path` re-pointed to tmp** (conftest): required because Flask's
  `send_from_directory` resolves relative upload folders against
  `app.root_path` pinned at import. Jinja loader searchpath re-anchored to
  repo `templates/` in the same fixture — new file-served routes work
  automatically; template lookups do not.
- **`login` fixture stores `str(user.id)`**, not username: `user_loader`
  is `db.get_or_404(UserTable, pk)` keyed on the `id` column. A username in
  session is the stale-cookie 404 path; that's `ghost_login`'s job only.
- **SelectField/choice forms need app context + often committed rows**:
  `forms.py` classes query the DB at construction. `test_forms.py` uses an
  autouse `app_env` context; seed-and-*commit* before calling helpers that
  open their own `app_context()` (`reset_password`, `import_potato_data`).
- **Nested context sees only committed rows** — flush is not enough.
- **Raw-sqlite seeding** (when the ORM FK graph is heavy, e.g. `IVTable`):
  open `sqlite3.connect("DATABASE/DB/nisers.db")` inside `app_env`; you must
  fill every NOT NULL column yourself and keep the placeholder count in sync.
- **WTForms 3.3**: `choices` must be tuples/lists, not raw values
  (`[5, 6]` crashes rendering — recorded gotcha).
- **No `pytest-xdist`** ever: shared globals + CWD (root AGENTS.md §8.6).

## Decisions

- `tests/__init__.py` exists so `from tests import factories` resolves;
  import helpers that way, not bare `import factories`.
- `--cov-fail-under=100` deliberately not in `pyproject.toml` until the gate
  is reachable; `.coveragerc` omits the excluded components already.
- Fake rhapi in `test_batch_sensor_qc.py` implements the
  `qid/count/data` paging contract (`page`, `pagesize`, `params`) so
  pagination and error branches are testable without network.
- `pytest.MonkeyPatch` used inline in `test_save_dict_to_db2.py` for
  `get_current_user_id` because `login_user` requires a real request
  dispatch; monkeypatching the helper is the narrower seam.
- Set-of-fixture names: `world` (full FK graph for save_* families) lives in
  `test_save_dict_to_db3.py`; extend it rather than reseeding per test.
