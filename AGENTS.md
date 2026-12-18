# NISER Tracker Local Database - Agent Guide

## 1. Project Overview

The NISER Tracker Local Database is a Flask + SQLAlchemy (SQLite) web application
for the CMS Outer Tracker module assembly workflow. It manages parts, workflows,
and quality control data.

- **Browser Requirement**: Chromium-based browsers only.
- **Database**: Single SQLite file at `DATABASE/DB/nisers.db`.
- **Access Layers**: Dual-layer access via Flask-SQLAlchemy (ORM) and raw `sqlite3`.

## 2. Local Overrides of the Global Agent Rules

- **Line Limit**: This file (`AGENTS.md`) may grow up to **1000 lines**,
  overriding the global 500-line cap. All other global rules apply.

## 3. Upstream / Third-party Components (Do Not Develop, Test, or Document)

These components are upstream submodules or borrowed code. Treat as external/opaque.

- **`format_py4db/`**: Git submodule for CERN DCA upload formatting. Lazily
  imported by `app.py` for various workflows. Treat as an external API;
  do not refactor.
- **`static/jsroot`**: Upstream jsroot submodule, served via `/jsroot/...`.
- **`rhapi.py`**: Borrowed CERN RestHub/SSO client. Excluded from test
  coverage. Mock `RhApi` at the `batch_sensor_qc` boundary.
  Do not refactor or lint-block.

## 4. Folder Layout

- **`DATABASE/`**: SQLite DB and file uploads.
- **`forms.py`**: WTForms definitions.
- **`database_tables.py`**: SQLAlchemy models.
- **`app.py`**: Main application entry point and routes.
- **`workflow_viewer.py`**: Workflow-specific read models and templates.
- **`batch_sensor_qc.py`**: DCA batch processing and plotting.
- **`utilities/`**: Helper modules for persistence, conversion, and logic.
- **`routes/`**: Blueprint-based endpoints.
- **`services/`**: Deployment and cron configurations.
- **`scripts/`**: Maintenance and sync scripts.
- **`templates/`**: Jinja2 templates.
- **`static/`**: CSS, JS, and images.

## 5. Commands

### 5.1 Setup and Run

- **Clone**: `git clone --recurse-submodules REPO_URL`
- **Venv**: `python3 -m venv venv && source venv/bin/activate`
- **Deps**: `pip install -r requirements.txt && pip install -r requirements-dev.txt`
- **Run**: `source setup.sh && python3 app.py`

### 5.2 Administration

- **User Management**: `python3 -m utilities.add_user`,
  `python3 -m utilities.reset_password`
- **DB Sync (NISER Network)**: `./scripts/sync_DATABASE.sh --delete`
- **Update** (NISER network, run from repo root):

  ```bash
  git pull --recurse-submodules origin develop
  ./scripts/sync_DATABASE.sh --delete
  flask db upgrade
  systemctl --user restart flask-app.service
  ```

### 5.3 Maintenance

- **Docs build**: `python -m mkdocs build --strict` (deps in
  `requirements-dev.txt`); **Docs lint**: `mdl docs/` (style:
  `.mdlrc` + `docs_style.rb`, MD013 off, MD029 ordered)
- **Theme overrides**: `docs/css/extra.css`, registered via top-level
  `extra_css: [css/extra.css]` in `mkdocs.yml`. MkDocs emits it after
  `css/base.css`, so no `!important` needed. It widens the TOC `col-md-3` to
  one-third and gives `#toc-collapse.card` (not `.bs-sidebar.card`, which the
  theme's `max-height: 90%` rule targets and never matches) a viewport-bound
  scroll area; all behind `@media (min-width: 768px)`. TOC links also use
  `--bs-body-color`/`--bs-emphasis-color` (gray, black on hover/active) to
  match the light header instead of the theme's blue links.
- **Header**: `theme.nav_style: light` in `mkdocs.yml` selects the theme's
  stock Bootstrap light navbar (`navbar-light bg-light`) instead of the
  default blue `primary`; header height stays 3.5rem, which the TOC scroll
  `max-height` calc depends on.
- **Color mode**: `theme.color_mode: light` + `user_color_mode_toggle: true`
  render the theme's Light/Dark/Auto menu in the topbar
  (`js/darkmode.js`, persisted in localStorage `mkdocs-colormode`). Bootstrap's
  `.navbar.bg-light` paints a fixed light gradient, so `extra.css` clears
  `background-image` and swaps the surface plus `--bs-navbar-*` vars under
  `[data-bs-theme="dark"]`; without that the header stays light on a dark page.
- **Docs sync**: after every run, check whether the change needs a `docs/` page,
  a `mkdocs.yml` nav entry, or a `docs/reference/` docstring stub (the nav must
  list every docs page). If so, write or update it, verify with
  `python -m mkdocs build --strict` and `mdl docs/`, and commit it with the code
  change that made it necessary.
- **Lint**: `black FILES`, `flake8 FILES`, `mdl AGENTS.md`
- **Services**: `systemctl --user {status,stop,start,restart} flask-app.service`
- **Crontab**: `./services/crontab.sh | crontab -e`

## 6. Environment

- **Exports (`setup.sh`)**: `POTATODIR=/potatodata`, `TEST_OUTPUT_FILES_DIR`,
  `ANALYZER_FILES_DIR`, etc.
- **Logs**: `logs/app.log`, `logs/systemd.log*`, `logs/systemd.err*`.
- **Cron**: Restarts at `0 2 * * *` and `0 14 * * *` per
  `services/cron_time.conf`.

## 7. Git Workflow

- Feature branches off `develop`; MRs to `develop` or `master`.
- `git pull --recurse-submodules` and `git submodule update --init --recursive`
  are required.
- Do not edit `migrations/` history manually.
- 4-space indentation; run `black` and `flake8` before committing.

## 8. Architecture and Runtime Contracts

### 8.1 No application factory

`app.py` creates `app`, `db`, and extensions at module level on import.

- Import `app` exactly once per test process.
- Side effects on import: creates `DATABASE/UPLOADS`, opens logs, configures
  extensions.
- Circular imports are common; do not rely on order.

### 8.2 Two database access layers, one file

- ORM: Flask-SQLAlchemy for writes and most views.
- Raw SQLite: Used in `workflow_viewer.py` and `viewer_tools.py`.
- Tests must patch both: SQLAlchemy URI and `app.db_dir` (used by `query_db`).

### 8.3 Paths are process-CWD relative

Most upload and DB paths are relative to `os.getcwd()`. Tests must use
`monkeypatch.chdir(tmp_path)` and recreate the expected `DATABASE/` and
`services/` (symlink) structure.

### 8.4 Flask-SQLAlchemy 3.1 single-app engine

To isolate tests, dispose and replace the engine in `db.engines[None]` after
import.

### 8.5 Request-context dependencies

- `get_current_user_id()` requires `current_user`.
- `url_for()` and `inject_port` require request context.
- `login_manager.user_loader` uses `db.get_or_404(UserTable, username)`.
  Stale cookies result in a 404.

### 8.6 Mutable module state and process locks

- `save_dict_to_db.py` holds mutable global lookups.
- Potato import uses `fcntl.flock` on `/tmp/*.json`.
- **No parallel testing** (`pytest-xdist`) due to shared globals and CWD.

## 9. Model and Data Invariants

- **Soft Delete**: `valid=False` invalidates a row (elog entry written);
  row is not deleted.
- **Consumption**: `used=True` marks parts consumed downstream.
- **V-Tables**: Visual inspection tables (`VSensorTable`, etc.) are
  independent duplicate rows, not views.
- **Files**: Stored as comma-separated strings (e.g., `dir/file1,dir/file2`).
- **IDs**: Business strings (`sensor_id`, `kapton_id`) are NOT primary keys.
  FKs in workflow tables use integer PKs.
- **ModuleFinalTable**: Has duplicate `status`/`status_history` declarations;
  Python keeps the last one.

## 10. Module-by-Module Map

- **`app.py`**: ~5.8k lines. Central dispatch, routes, `workflow_model_map`,
  `STATUS_LIST`.
- **`database_tables.py`**: ~40 models. Hubs, workflows, `IVCVQCTable`,
  `PotatoTable`.
- **`forms.py`**: ~40 classes. `*CLI` variants use `StringField` for IDs.
- **`batch_sensor_qc.py`**: DCA pipeline. `login_dca()` returns an
  authenticated `RhApi` (mocked in tests).
- **`utilities/list_service.py`**: Central query/filter logic
  (`build_filters`, `fetch_tuples`).
- **`utilities/save_dict_to_db.py`**: Persistence, lineage (`propagate_*`),
  and potato/burn-in matching.
- **`utilities/dca_upload.py`**: DCA status checking; success marker is
  `"Response code: 200"`.

## 11. Testing Strategy

### 11.1 Canonical Test Harness (`tests/conftest.py`)

```python
import os
import sys
from pathlib import Path
import pytest
from sqlalchemy import create_engine
from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
os.chdir(REPO_ROOT)

import app as app_module
from database_tables import UserTable

@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "DATABASE/DB").mkdir(parents=True)
    (tmp_path / "DATABASE/UPLOADS").mkdir(parents=True)
    (tmp_path / "services").symlink_to(REPO_ROOT / "services",
                                       target_is_directory=True)

    db_path = tmp_path / "DATABASE/DB/nisers.db"
    uri = f"sqlite:///{db_path}"
    app_module.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False,
                                SQLALCHEMY_DATABASE_URI=uri)
    app_module.db_dir = str(tmp_path / "DATABASE")

    with app_module.app.app_context():
        app_module.db.session.remove()
        app_module.db.engines[None].dispose()
        app_module.db.engines[None] = create_engine(uri)
        app_module.db.create_all()
        yield app_module
        app_module.db.session.remove()
        app_module.db.engines[None].dispose()
```

### 11.2 Coverage Gate

Target: **100% coverage** for `app`, `database_tables`, `forms`,
`workflow_viewer`, `batch_sensor_qc`, `routes`, and `utilities`.

- **Exclusion**: `rhapi.py`, `format_py4db/`, `migrations/`.
- **Command**:

```bash
python -m pytest tests -q \
  --cov=app --cov=database_tables --cov=forms --cov=workflow_viewer \
  --cov=batch_sensor_qc --cov=routes --cov=utilities \
  --cov-branch --cov-report=term-missing --cov-fail-under=100
```

### 11.3 Minimum Route Matrix

For every route group, test:

- **GET anonymous**: Redirects to login (except public routes).
- **GET authenticated**: Success (200) with empty and seeded DB.
- **POST success**: Inserts row, sets `used` flags, writes `elog`,
  saves files, redirects.
- **POST failure**: Re-renders with errors, no DB side effects.

## 12. Known Code Gotchas

- **Unreachable Code**: `app.py::inventory` (double return); `toggle_used`
  missing None-check; `StationTable.valid` typed `Mapped[str]` vs Boolean
  column.
- **Auth**: `login` reads `username` from `request.form` despite form
  field being `email`.
- **Required markers**: `templates/_required_marker.html` is included by both
  base layouts and is the only place for the red `*` CSS/script. Never add an
  `input[required] + label` rule; raw forms put the next field's label after a
  required input. Use `control.labels` (already in the partial) instead.
- **Filter help**: each workflow form declares a `filter_help` dict of field
  name to tooltip text. `templates/_filter_help.html` is the only place for
  the marker CSS and the client-side injection; pipeline pages use its
  `help_marker` macro.
- **Tooltip clipping**: `.table-responsive { overflow-x: auto }` forces
  `overflow-y` to `auto`, clipping the tall `.filter-help::after` tooltip on
  `potato_analysis_details.html`. The grade table wrapper carries the extra
  `potato-grade-table` class with `overflow: visible` scoped in that
  template's `<style>` block; `table-responsive` is kept for existing tests.

Fixed this session (no longer blockers): `save_files.save_multi_files`
duplicate except, `viewer_tools.py` duplicate `compress_consecutive`,
`password_checks` username case-sensitivity + unpack bug in
`add_user`/`reset_password`, `Noise Test GIPHT` vs `Gipht` key mismatch
 (code + migration `b8d7f9e9466f`), `get_undetached_ids`
UnboundLocalError path, `_paginate_list` unreachable branch, `fetch_array`
`ValueError(Ellipsis)` placeholder, `register`/`login`/`ModuleData` dead
forms removed, `SensorIVTest.station` renamed to `station_id`, the
Kapton Gluing editor's raw-int `cooling_point` choices fixed (string
choices now render and save), and the needle-metrology CLI removed
(`NeedleMetrologyFormCLI`, `CLI_needle_metrology_form`,
`get_dict_needle_metrology_cli`; deltas are now computed by
`calculate_and_plot_metrology` from the CSV scans).

## 13. Decisions

- **Noise workflow URLs**: `Noise Test Gipht` is the shared editor/viewer
  key. Previously issued `GIPHT` viewer links redirect with filters intact;
  old workflow action paths still resolve to the same records.

- **1000-line Override**: AGENTS.md is allowed to exceed the 500-line global
  cap to accommodate full project context.
- **Submodule Exclusion**: `format_py4db` and `jsroot` are treated as
  opaque external components.
- **rhapi.py Exclusion**: Borrowed code excluded from testing and
  refactoring; mocked at the consumer boundary (`batch_sensor_qc`).
- **Gluing glue batches**: Kapton Gluing requires Polytec 601 part-A/B;
  Sensor Gluing and Hybrid Gluing require Polytec TC437 part-A/B. All are
  `DataRequired` select fields, so the shared required-marker partial stars
  them.
- **Module Pipeline live stats**: `templates/module_pipeline.html` recomputes
  the stats row in JS from `data-present-steps` (rendered with the same
  `steps.get(step)` truthiness test `app.py` uses for `step_stats`), never from
  cell text — a present step can render `—`. `app.py` server counts stay the
  no-JS/initial fallback; keep the two rules in sync.
- **Sensor Pipeline live stats**: `templates/sensor_pipeline.html` does the
  same from `data-present-steps` / `data-has-sensor-gluing`, and derives its
  `sensor_total` header from `len(sorted_data)` (listed rows), not from the
  valid-`SensorTable` inventory count — an inventory sensor with no workflow
  row has no table row, so the two numbers would otherwise drift on first
  paint. "Problematic" is exactly `damaged_sensors`
  (`status IN ('Damaged','Bad','Not Usable') AND valid = 1`), "good" its
  complement.
- **Skeleton Pipeline live stats**: `templates/skeleton_pipeline.html`
  recomputes total, per-step, and module counts from row
  `data-present-steps` / `data-disassembled` / `data-in-module` attributes.
  "Disassembled" is `Skeleton Preparation.is_flagged`; "Skeleton not in
  module" hides rows with `Hybrid Gluing.module_id`. Server counts remain the
  no-JS/initial fallback.

- **Docstring Campaign (agent/docstring, 2026-11)**: Google-style docstrings
  added repo-wide (381 docs commits), one commit per object, docstrings only
  (docstring-only verified via AST diff vs develop). Model class docstrings
  must sit above `__tablename__` (PEP 257) or they are not real docstrings.
  Open questions logged in `DOCSTRING_QUESTIONS.md`; per-module status in
  `DOCSTRING_PROGRESS.md`. `mkdocs.yml` + `docs/` added for mkdocstrings
  (`mkdocs build --strict` passes on mkdocstrings-python 2.x with
  `docstring_options:` nesting; install mkdocs+mkdocstrings[python] in the
  venv to build).
- **Potato detail/JSROOT/download routes**: all four routes take the grader XML
  filename stem (`potato_grader_stem`) instead of a numeric id; duplicate stems
  across upload branches prefer `dca_upload_flag=True`, then `False`, then `None`.
  Rows whose metadata cannot form a usable stem return 404.
- **Latest skeleton download**: public
  `GET /get_latest_skeleton_file/<module_id>` 302s to
  `/download_skeleton_test_file/<stored name>` or, on failure, to
  `.../<module_id>/404.txt`. The stored file is the newest valid
  `SkeletonTestTable.root_file` of the skeleton taken from the module's newest
  valid `HybridGluingTable` row; `valid` rows only, rows without a ROOT file
  skipped, newest `working_datetime` first. The 404.txt view is HTTP 200
  text/plain so a plain `wget` writes it.
- **Potato import batching**: `import_potato_data` scans `DATA_DIRS` once
  (`_potato_xml_files`) and parses every file name once
  (`extract_data_from_file_name`), handing both lists to
  `refresh_lookup_tables(files=..., filename_rows=...)`; the rows become the
  `parsed_data` global, so `extract_data_from_file` copies the row it is
  given instead of splitting the name again. It takes one
  `POTATO_KEY_COLUMNS` snapshot instead of a per-file `filter_by`,
  and inserts new rows in `POTATO_IMPORT_CHUNK_SIZE` (500) `executemany`
  chunks with one commit each; a failed chunk rolls back into
  `failed_files`. Parsing stays serial (the GIL made threads slower).
- **Potato parse cache**: `problem_type`/`run_type` (the only XML-body
  fields) are cached per absolute path in
  `/tmp/potato-parse-cache-<UID>.json` (`POTATO_PARSE_CACHE_PATH`,
  `_read_potato_parse_cache`, `_write_potato_parse_cache`); the map is read
  from disk once per Flask process (`_get_potato_parse_cache`) and kept in
  memory (`_store_potato_parse_cache`). Each run rebuilds the map from the
  files it scanned, so deleted/moved paths drop out and nothing is written
  when the map is unchanged. `dca_upload_flag`
  is never cached (a `.root` can appear later) and neither are the
  name-derived columns. `?force=1` on `/full_reset_potato_table` (the `-f`
  button beside Full Reset) bypasses the cache; `/run_potato_import` always
  uses it. Tests get an isolated cache path and a cold map from
  `tests/conftest.py::app_env`.
