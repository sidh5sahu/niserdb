# Project agent guide

This file is the project-specific companion to the global agent rules and to
`README.md` / `DEVELOPERS.md`. It does not repeat setup, folder layout, git
workflow, or deployment instructions. Read those first.

Scope of this file: the runtime contracts of this Flask application and the
concrete strategy for reaching and keeping **100% Python test coverage**. If a
change alters one of the contracts below, update this file in the same change.

Line numbers are deliberately omitted; they rot. Use the named symbols with
`grep` / LSP.

---

## 1. Non-negotiable architectural facts

These are the constraints that make tests easy or impossible. Do not "clean
them up" incidentally; changing them is an architectural change and needs its
own task.

### 1.1 No application factory

`app.py` creates a module-level `app`, `db`, `login_manager`, form mappings,
and logger at import time. There is no `create_app()`. Consequences:

- Import `app` exactly once per test process. Do not re-import after changing
  the working directory or configuration; Python will reuse the module and the
  old engine.
- Importing `app` performs side effects in the current working directory:
  creates/reads `.secret_key`, creates `DATABASE/UPLOADS`, opens
  `logs/app.log`, configures Flask extensions, registers the blueprint, and
  sets `matplotlib` to the `Agg` backend.
- `app` imports `utilities.*`; several utilities import `app` or
  `database_tables` back. Treat the import graph as circular and never rely on
  import order in tests.

### 1.2 Two database access layers, one file

The application uses both:

1. **Flask-SQLAlchemy** (`db.session`, `Model.query`, `db.get_or_404`) for
   writes and most template data.
2. **Raw `sqlite3`** for viewer/report queries in:
   - `app.py` (`sensor_summary_viewer`, `module_summary_viewer`,
     `module_enotes`, `query_db`);
   - `workflow_viewer.py` (`query_db` and every viewer branch);
   - `utilities/viewer_tools.py` (nearly every `get_*` and `download_*`).

   Other report routes (`sensor_pipeline`, `module_pipeline`,
   `skeleton_pipeline`, `inventory`, `show_database_table`, `potato_viewer`)
   use SQLAlchemy (`text(...)`, `Model.query`) and therefore follow the ORM
   engine, not `db_dir`.

Most raw connections use the **relative** path `DATABASE/DB/nisers.db`;
`app.py::query_db` instead builds its path from the module-level absolute
`db_dir`. The SQLAlchemy URI is also absolute, computed at import in `app.py`.
A test fixture must make all three point at the same temporary file. Patching
only one layer produces tests that write through the ORM and read stale
production data through SQLite.

`utilities/create_dict_using_forms.py` has its own relative `DB_PATH`
constant for selection queries; the CWD fixture covers it. Patch the constant
only in tests that deliberately avoid changing CWD.

### 1.3 Paths are process-CWD relative

Almost every upload folder, `SAVE_DIR`, `DCA_SENSOR_IVCVQC`, `services/…`, and
the raw SQLite path are relative strings resolved against `os.getcwd()` at
call time. Tests must either:

- `monkeypatch.chdir(tmp_path)` and create/symlink the expected tree, or
- patch every path constant in every module under test.

The first option is the project standard. It requires at least:

```
tmp_path/
  DATABASE/DB/nisers.db
  DATABASE/UPLOADS/
  services -> <repo>/services
```

`services` must be symlinked (or copied) because the global template context
processor `utility_processor` reads `services/cron_time.conf` on **every**
template render. Missing that file breaks almost every route test with an
unrelated `FileNotFoundError`.

### 1.4 Flask-SQLAlchemy 3.1 single-app engine

`db.init_app(app)` stores the engine under the key `None` in
`db.engines`. To isolate a test, replace that engine after import:

```python
app_module.db.engines[None].dispose()
app_module.db.engines[None] = create_engine(f"sqlite:///{db_path}")
```

Then call `db.create_all()`. Changing only
`app.config["SQLALCHEMY_DATABASE_URI"]` after import is not enough; the engine
has already been created. Update the config as well for code that reads it.

Do not use `db.drop_all()` against the checked-out `DATABASE/DB/nisers.db`.
Never point tests at that file; it can contain real local data.

### 1.5 Request-context dependencies

Several helpers are not pure functions:

- `get_current_user_id()` / `get_current_username()` read Flask-Login's
  `current_user`. In an anonymous request they return `None`; outside a
  request context the proxy resolves to `None` and `.is_authenticated` raises
  `AttributeError`. Most `save_*` functions require a non-null user FK, so
  unit-testing them needs either a `test_request_context()` +
  `login_user(user)`, or a targeted monkeypatch of those helpers.
- `logger_add()` reads `g.username` and `request.remote_addr`.
- `url_for()` is used inside data-building helpers (for example
  `_row_to_sensor_dict`), so those helpers need a request context.
- `inject_port` reads `request.environ.get("SERVER_PORT")`; it is safe with
  the Flask test client but not with a bare app context.

### 1.6 Mutable module state and process locks

- `utilities/save_dict_to_db.py` keeps `parsed_data`, `PARSED_LOOKUP`,
  `NOISE_LOOKUP`, `BURNIN_LOOKUP`, and `DATA_DIRS`. `DATA_DIRS` is hardcoded
  to `/potatodata/...`, despite `setup.sh` exporting `POTATODIR`. Tests must
  monkeypatch `DATA_DIRS` and reset the lookup globals.
- Potato import and reset use `fcntl.flock` on
  `/tmp/import-potato-lock-<uid>.json` and `/tmp/reset-potato-lock-<uid>.json`.
  Tests that exercise contention need subprocesses or a second file
  descriptor; same-process re-locking semantics are not a substitute.
- Do not run tests in parallel (`pytest-xdist`) until these globals, the CWD
  change, and the single Flask app are refactored. Parallel workers will
  corrupt each other's engine, cwd, and lock state.

---

## 2. Canonical test harness

Create `tests/conftest.py` with this shape. It has been exercised against the
current code: login, `/home`, `/workflow_viewer`, `/stations`,
`/module_pipeline`, and `/inventory` all return 200 with it.

```python
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
os.chdir(REPO_ROOT)  # import app from the real root, before any test chdir

import app as app_module  # noqa: E402
from database_tables import UserTable  # noqa: E402


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "DATABASE/DB").mkdir(parents=True)
    (tmp_path / "DATABASE/UPLOADS").mkdir(parents=True)
    (tmp_path / "services").symlink_to(REPO_ROOT / "services", target_is_directory=True)

    db_path = tmp_path / "DATABASE/DB/nisers.db"
    uri = f"sqlite:///{db_path}"

    app_module.app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SQLALCHEMY_DATABASE_URI=uri,
    )
    # query_db() uses this absolute value; the other raw connections use CWD.
    app_module.db_dir = str(tmp_path / "DATABASE")

    with app_module.app.app_context():
        app_module.db.session.remove()
        app_module.db.engines[None].dispose()
        app_module.db.engines[None] = create_engine(uri)
        app_module.db.create_all()

        yield app_module

        app_module.db.session.remove()
        app_module.db.engines[None].dispose()


@pytest.fixture()
def client(app_env):
    return app_env.app.test_client()


@pytest.fixture()
def user(app_env):
    user = UserTable(
        username="tester",
        name="Test User",
        password=generate_password_hash("correct horse battery staple"),
        is_active=True,
    )
    app_env.db.session.add(user)
    app_env.db.session.commit()
    return user


@pytest.fixture()
def auth_client(client, user):
    response = client.post(
        "/login",
        data={"username": "tester", "password": "correct horse battery staple"},
    )
    assert response.status_code == 302
    return client
```

Rules for the harness:

- Keep the import of `app` at conftest module scope, after setting the real
  repo root. Do not import it inside a fixture that has already changed CWD.
- `login` reads `request.form["username"]` directly, even though `LoginForm`
  declares an `email` field. Post `username`; the route never calls
  `validate_on_submit()`.
- Keep `WTF_CSRF_ENABLED=False` in tests. Do not disable CSRF in application
  code.
- The `services` symlink is not optional for route tests.
- If a test needs a different app config, use `app_env.app.config` and restore
  it; do not create a second Flask app.
- Each test gets a fresh DB file and a fresh engine. Do not share `tmp_path`
  across tests.
- `UserTable.password` is `String(100)`, while the default
  `generate_password_hash` output is longer (162 chars for scrypt in the
  current environment). SQLite ignores the length, so the fixture works; do
  not add a length assertion, and do not switch the test DB to a backend that
  enforces it without fixing the column.

### 2.1 Fixture graph

Suggested layout:

```
tests/
  conftest.py          # the harness above
  factories.py         # graph builders, no assertions
  test_utilities_*.py  # pure/helper/persistence tests
  test_routes_*.py     # client/auth_client tests
  test_integrations.py # rhapi/batch_sensor_qc with fakes
```

The schema has no database-level cascades and almost every workflow row has
non-null FKs. Build the graph in dependency order with the ORM and commit
once; use raw `sqlite3` only when the test is specifically about the raw read
layer. A factory module such as `tests/factories.py` is appropriate.

Generate the authoritative required-FK list from the models instead of
trusting this prose:

```python
from database_tables import db

for mapper in db.Model.registry.mappers:
    model = mapper.class_
    required = [
        (col.name, next(iter(col.foreign_keys)).target_fullname)
        for col in model.__table__.columns
        if col.foreign_keys and not col.nullable
    ]
    print(model.__name__, required)
```

Minimum graph:

1. `UserTable`
2. `DateTimeTable` (`working_datetime`)
3. `TempHumiDewTable` (`temperature`, `dew_point`, `humidity`)
4. `StationTable` (`date_time_id`, `user_id`, plus required `station_name`,
   `station_location`, `files`)
5. `MaterialReceivingCommonTable` (`user_id`, `date_time_id`,
   `temp_humi_dew_id`, `station_id`, `received_from`, `material_name`)
6. Material rows linked to the common row:
   `JigTable`, `ModuleCarrierTable`, `SensorTable`, `FEHTable`, `SEHTable`,
   `MainBridgeTable`, `StumpBridgeTable`, `KaptonStripsTable`,
   `VTRxTable`, `GroundBalancerTable`, `GlueTable`, `BondWireTable`,
   `WireBonderWedgeToolTable`, `OtherTable`.
7. Workflow rows. Most carry `date_time_id`, `user_id`,
   `temp_humi_dew_id`, and `station_id`; `ModuleFinalTable`,
   `ModuleAdditionalCommentTable`, and `BurninTestTable` are exceptions.
   Always confirm with the model's `nullable=False` columns, then add the
   specific parents:
   - `KaptonGluingTable`: sensor, long/short Kapton strips, glue A/B, jig,
     station.
   - `SensorHVTailBondingTable`, `SensorHVTailPullTestTable`,
     `SensorHVTailEncapsulationTable`, `HVTable`, `IVTable`: sensor and
     station plus the part-specific bond-wire, glue, jig, and file fields.
   - `SensorGluingTable`: top/bottom sensor, main bridge L/R, stump bridge
     SEH/GB, module carrier, jig, glue A/B, station.
   - `SkeletonTable`: FEH L/R, SEH, VTRx, ground balancer, glue, jig,
     station, plus the skeleton-specific material fields.
   - `NeedleMetrologyTable`: parent sensor-gluing row via `sensor_gluing_id`
     (the form's `module_id` is a business selector resolved to that FK),
     station, jig.
   - `SkeletonTestTable`: skeleton, station.
   - `HybridGluingTable`: sensor gluing, skeleton, glue, jig, station.
   - `PullTestTable`, `WireBondingTable`: hybrid gluing plus their own
     glue/wire/wedge-tool fields.
   - `ReadyForEncapsulationTable`: hybrid gluing, date, user (no station or
     temp/humidity).
   - `ModuleEncapsulationTable`: hybrid gluing.
   - `ModuleEncapsulationGlueHeightTestTable`: module encapsulation.
   - `NoiseTestGiphtTable`: hybrid gluing, station, test metadata.
   - `ModuleFinalTable`: sensor gluing, production date.
   - `ModuleAdditionalCommentTable`: module identity plus comment.
   - `BurninTestTable`: start user/date-time and run metadata; slot module
     IDs and stop fields are nullable until populated, and it has no station
     or temp/humidity FK.
   - `IVCVQCTable`: user and sensor FKs plus batch/sensor metadata;
     `sensor_label` and `batch_id` drive the QC dashboard.
8. `PotatoTable`: standalone required fields (`module_name`,
   `working_datetime`, `temperature`, `test_type`, `ph2acf_version`,
   `run_type`, `analysis_version`, `grader_version`, `grade`, `status`) and no
   FK parents; `valid` defaults true, while `dca_upload_flag` and workflow
   links are nullable.
9. `ElogTable` needs a user and a datetime as parents; `action`,
   `table_name`, and `table_rows` are also non-null.

Important: several “IDs” are business strings, not primary keys:
`SensorTable.sensor_id`, `FEHTable.feh_id`, `SEHTable.seh_id`,
`MainBridgeTable.main_bridge_id`, `StumpBridgeTable.stump_bridge_id`,
`KaptonStripsTable.kapton_id`, `GlueTable.glue_batch_id`,
`BondWireTable.spool_id`, `WireBonderWedgeToolTable.wedge_tool_id`,
`ModuleCarrierTable.module_carrier_id`, `VTRxTable.vtrx_id`,
`GroundBalancerTable.ground_balancer_id`, `OtherTable.material_id`.
Workflow FK columns such as `sensor_id`, `jig_id`, `glue_part_A_id` are
integer primary keys. Do not assert that a form’s displayed sensor label equals
the stored FK.

### 2.2 Model invariants to assert

- `valid=False` is the soft-delete/invalidated state. Invalidation keeps the
  row and writes an `ElogTable` entry; it does not delete.
- `used=True` means a part is consumed by a downstream workflow. Selection
  queries filter `valid=True, used=False`; tests for “available choices” must
  seed both used and unused rows.
- `status` is a free string from `STATUS_LIST` in `app.py`; `status_history`
  is newline-appended text, not a child table.
- `parent_history` is text used by lineage views; `propagate_parent_lineage`
  and `propagate_child_heritage` are the only writers that matter.
- `files` and `dca_logfiles` are comma-separated bare filenames or
  `date_time_directory/filename`; `process_uploaded_files` turns them into
  URLs. Test both empty and multi-file values.
- Visual inspection tables (`VSensorTable`, `VFEHTable`, …) are **separate
  duplicate rows**, not SQL views. They carry their own `valid`, `status`,
  `status_history`, and parent FKs.
- `ModuleFinalTable` declares `status` and `status_history` twice. Python
  keeps the second declaration; there is still only one column. Do not write a
  test that expects two status columns.

---

## 3. Runtime map

### 3.1 Entry points

- `app.py` — the Flask app, all page routes, workflow dispatch, QC dashboard,
  file serving, DCA attribute/detach actions, and `if __name__ == "__main__"`
  development server. `get_port()` reads `utilities/user_port.json` and calls
  `os.popen("whoami")`; it is not used by tests of the WSGI app.
- `workflow_viewer.py` — request-time viewer implementation; imports
  `viewer_tools`, opens raw SQLite connections, and renders per-workflow
  templates. It is imported by `app.py`, not a separate service.
- `batch_sensor_qc.py` — importable DCA batch pipeline (`login_dca`,
  `process_batch`, plotting/CSV helpers). Network and CERN SSO live here and in
  `rhapi.py`.
- `utilities/save_dict_to_db.py` — persistence and lineage; commits
  independently; also contains potato import and burn-in/noise matching.
- `utilities/create_dict_using_forms.py` — WTForms → dict converters; saves
  uploaded files as a side effect.
- `utilities/viewer_tools.py` — raw-SQL read models and file-serving helpers
  for every viewer.
- `routes/resources_endpoints.py` — blueprint serving uploaded resources,
  all `@login_required`.
- `services/` and `scripts/` — shell/cron/deployment helpers; not imported by
  the app.

### 3.2 Import-time and per-request behavior

- `app.py` sets `matplotlib.use("Agg")`; plot tests can assert files exist and
  are non-empty, not pixel content.
- `app.py` configures `TimedRotatingFileHandler("logs/app.log", ...)` and
  disables the Werkzeug logger. Tests should not assert on log file contents;
  use `caplog` only where the logger is the contract.
- `@app.context_processor utility_processor` calls
  `get_crontime_from_config()` on every render. The config is
  `services/cron_time.conf`; each non-empty line is a cron expression. An
  empty/missing file raises during rendering.
- `@app.context_processor inject_port` returns
  `request.environ.get("SERVER_PORT")`.
- `login_manager.user_loader` uses `db.get_or_404(UserTable, id)`. A stale
  session cookie therefore produces a 404 during request handling, not a
  redirect to login.
- `app.py` registers `endpoints_bp`; blueprint endpoints are named
  `endpoints.<filename>` and require login.

### 3.3 Route surface and auth

Public (no `@login_required`) routes, intentionally or not; tests must pin the
current behavior unless a task explicitly changes auth:

- `/`, `/login`, `/nologin`, `/secret`
- `/download_<folder_name>_file/<path:filename>`, `/get_image/<filename>`,
  `/download/<filename>`
- `/parent-history/<category>`
- `/api/sensor_summary/<sensor_name>`, `/api/module_summary/<module_id>`

Authenticated page routes include:

- `/home`, `/logout`, `/workflow_editor`, `/workflow_viewer`,
  `/material-viewer/<category>`, `/stations`, `/show_database_table`,
  `/query_db`, `/module_enotes`, `/sensor_summary*`, `/module_summary*`,
  `/module_pipeline`, `/sensor_pipeline`, `/skeleton_pipeline`,
  `/potato_viewer`, `/inventory`, `/cp_summary`, `/sensor_qc_dashboard`.
- Form routes: `/station_form`, `/CLI_HV_form`, `/CLI_IV_form`,
  `/CLI_skeleton_test_form`, `/CLI_Noise_test_form`,
  `/CLI_Needle_Metrology`, `/add_data`, `/visual_inspection_data`,
  `/edit_entry/<workflow_name>/<int:entry_id>`.
- Mutations: `/status_update/<category>/<int:entry_id>/<part_id>`,
  `/toggle_used/<category>/<int:entry_id>`,
  `/invalidate_entry/<workflow_name>/<int:entry_id>`,
  `/burnin_test_stop/<int:primary_id>/<int:run_number>`,
  `/bulk_detach/<category>`, `/detach_part/<category>/<int:entry_id>/<part_id>`,
  `/detach_part_dca_upload/<category>/<int:entry_id>/<part_id>`,
  `/attribute_dca_upload/<table_name>/<int:entry_id>/<part_id>/<attribute_type>/<attribute_value>/<attribute_backend_prefix>`,
  `/mark_uploaded_noise_test_gipht/...`,
  `/ready_for_encapsulation/<int:hybrid_gluing_id>/<module_name>`,
  `/upload_module_encapsulation_glue_height_test/...`,
  `/mark_uploaded_burnin_module/<int:entry_id>/<slot>`,
  `/mark_uploaded_burnin_all_modules/<int:entry_id>`.
  `/<workflow_name>/skeleton/<int:entry_id>/disassemble` is currently
  **not** login-protected; do not copy that pattern.
- Upload confirmation routes:
  `/confirm_sensor_iv_upload`, `/confirm_sensor_gluing_upload`,
  `/confirm_needle_metrology_upload`, `/confirm_hybrid_gluing_upload`,
  `/confirm_pull_test_upload`, plus the authenticated `preview_*` routes
  (`preview_sensor_iv`, `preview_sensor_gluing`, `preview_needle_metrology`,
  `preview_hybrid_gluing`, `preview_pull_test`).
- QC actions: `/create_batch` (POST), `/api/fetch-local-db` (POST),
  `/api/visual-inspection/upload` (POST), `/run_potato_import`,
  `/full_reset_potato_table`, `/sensor_qc_file/<path:filename>`.

When adding a route, add it to this list and test both anonymous and
authenticated access.

### 3.4 Workflow form pipeline

`/add_data` is the central mutation path:

1. GET selects a `workflow_name` and constructs the WTForms object, populating
   `choices` from `fetch_tuples` / `fetch_available_ids`.
2. POST calls `validate_on_submit()`.
3. On success, a converter in `utilities/create_dict_using_forms.py` builds a
   plain dict, saving files as a side effect.
4. A saver in `utilities/save_dict_to_db.py` inserts the row, commits, writes
   `ElogTable`, and propagates lineage/used flags.
5. The route redirects, usually to the workflow viewer.

Test each branch at three levels:

- **Selection**: GET returns 200, choices exclude used/invalid rows, and the
  correct form/template is selected.
- **Validation failure**: POST with missing/invalid fields re-renders with
  errors and does not insert rows.
- **Success**: POST inserts exactly one workflow row, sets parent `used` flags
  as expected, writes exactly one elog row, saves expected files, and
  redirects.

Branch-specific notes:

- `Material Receiver` validates that each submitted material ID is absent
  from the selected table's valid IDs and absent from the same submission
  before saving. Test both violations.
- Visual inspection (`/visual_inspection_data` plus
  `FORM_MAPPING_VISUAL_INSPECTION`) writes V-table rows only; it is not part
  of `/add_data` and does not write the visual `status`/`status_history`.
- `Sensor Gluing` accepts top/bottom sensor orientation and carrier fields;
  `module_id` is generated/validated in the converter.
- `Skeleton Preparation` vs `Skeleton Test` are distinct tables and forms.
- `Noise Test Gipht` in `add_data` is spelled with lowercase `ipht`, while
  `workflow_model_map` contains `Noise Test GIPHT`. Any test that goes from
  `add_data` to a workflow action must account for the mismatch.
- `Module Final` and `Module Additional Comment` are separate rows; module
  final has production date, additional comment does not.
- `Burnin Test` is a two-step flow: start row, then stop route with run
  number. Test start without stop, stop, repeated stop, and slot upload flags.
- `CLI_*` forms are not aliases for `add_data`; they call their own converters
  and savers and must be tested directly.

---

## 4. External boundaries: mock only these

Do not mock SQLAlchemy, `db.session`, or the SQLite file. Use the real schema.

Mock or monkeypatch:

- `app.login_dca` and `app.process_batch` for `/create_batch`.
- `batch_sensor_qc.login_dca`, `rhapi.RhApi`, `requests.Session`, and
  `urllib3` for network tests. Never contact `cmsdca.cern.ch` from tests.
- `rhapi.CernSSO` / `load_credentials_from_file` when testing auth; use a
  temporary credential file with `chmod 600` semantics if the test is about
  file parsing.
- `format_py4db` / `py4dbupload` functions used by DCA attribute/detach and
  upload routes. They are imported lazily inside route functions, so patch the
  imported module attribute, not a top-level `app` name.
- `subprocess.Popen` in `rhapi.py` only for the browser/SSO path; do not spawn
  a browser.
- `matplotlib` output: assert existence/size; do not compare images.
- `datetime.datetime.now` only when a test needs a deterministic timestamp.
  Prefer asserting “a timestamp was written” over freezing global time.

Filesystem tests should use `tmp_path` and the CWD fixture. Assert:

- file exists under the expected upload subdirectory;
- stored value is the bare/relative filename the viewer expects;
- unsafe filenames are sanitized (`secure_filename`);
- duplicate filenames do not overwrite unrelated rows.

---

## 5. Coverage plan

Run the suite as `python -m pytest` from the repo root. The `-m` form puts
the repo root on `sys.path`, which is what makes `import app` work without
packaging the project.

### 5.1 Scope

Measure all first-party Python:

```
app.py
database_tables.py
forms.py
workflow_viewer.py
batch_sensor_qc.py
rhapi.py
routes/
utilities/
```

Exclude:

- `format_py4db/` (git submodule, third-party);
- `migrations/` (Alembic history, not runtime);
- `scripts/`, `services/` (shell/cron; not Python coverage);
- `if __name__ == "__main__":` blocks only, with a justified
  `# pragma: no cover`.

Do not add `# pragma: no cover` to route error branches, validation failures,
or exception handlers. Those are the branches most likely to regress.

Current repo state: there is no `tests/` directory and no coverage config.
`pytest` is installed in the working venv, but neither `pytest` nor
`pytest-cov` / `coverage` is declared in `requirements.txt`. Add the test
stack as development dependencies when wiring the gate; do not add
runtime-only test packages to the application requirements.

Suggested gate:

```
python -m pytest tests -q \
  --cov=app --cov=database_tables --cov=forms --cov=workflow_viewer \
  --cov=batch_sensor_qc --cov=rhapi --cov=routes --cov=utilities \
  --cov-branch --cov-report=term-missing --cov-fail-under=100
```

Add a `.coveragerc` (or `[tool.coverage.*]` in `pyproject.toml`) with
`branch = true`, the same `source` list, and the exclusions above. Do not rely
on command-line flags alone; CI and local runs must agree.

```ini
[run]
branch = True
source =
    app
    database_tables
    forms
    workflow_viewer
    batch_sensor_qc
    rhapi
    routes
    utilities

[report]
exclude_lines =
    pragma: no cover
    if __name__ == .__main__.:
```

Do not exclude `pass`, `raise NotImplementedError`, or route validation
branches; those are behavior that must be exercised or removed.

### 5.2 Test order that reaches coverage fastest

0. **Schema and forms smoke**: import `database_tables`, run `create_all()`
   (the fixture already does), instantiate every form class in `forms.py`,
   and exercise required-field/choice/file validators. This covers module
   bodies and converts schema typos into immediate failures.
1. **Pure helpers** (no Flask, no DB):
   - `app.get_port` with a patched `open`/`os.popen`: known user, unknown
     user fallback, and missing/invalid JSON (currently raises, not fallback).
   - `utilities/calculate_dew_point.py`
   - `utilities/password_utils.py` (including all failure returns)
   - `utilities/parentage_map.py`, `utilities/primary_part_map.py`
   - `utilities/nextcrontime.py` (`parse_field`, `parse_cron`, next-run
     calculations, invalid tokens)
   - `utilities/save_files.py` (single/multi, empty, unsafe name, save error)
   - `utilities/dca_upload.py`: `is_success` with a marker, no marker, and a
     missing/unreadable file.
   - `utilities/viewer_tools.py`: `split_module_name`,
     `title_case_to_snake_case`, `process_uploaded_files`,
     `process_uploaded_logfiles`, `compress_consecutive`,
     `strip_invalidated_lines`, `parse_history_entries`,
     `_parse_datetime_safe`, `serve_uploaded_file`.
   - `batch_sensor_qc.py`: `_sanitize_for_filename`, `_group_by_sensor`,
     `_xy_from_df`, `_plot_combined`, `_process_sensor`, and the `_fetch_*`
     helpers with a fake `rh` object.
2. **List/query service** (`utilities/list_service.py`): every operator in
   `build_filters` (`eq`, `ne`, `in`, `not_in`, `like`, `contains`, `gte`,
   `lte`), unknown field/operator, `fetch_tuples`, `fetch_array`,
   `fetch_available_ids`, sorting, and `include_empty`.
3. **Form converters** with lightweight stand-ins for WTForms fields:
   `SimpleNamespace(data=...)` and a fake file object exposing `filename` and
   `save()`. Patch `save_single_file` / `save_multi_files` only when the test
   is about the dict shape; keep separate tests for the real save helpers.
4. **Persistence** (`save_dict_to_db.py`) against the seeded temp DB:
   every `save_*`, `save_datetime_to_db`, `save_temp_humi_dew_to_db`,
   `save_elog_to_db`, `update_record`, `propagate_*`, `save_batch_results_to_db`,
   potato parse/import/reset, burn-in/noise matching.
   Also cover `utilities/add_user.py::add_user` (success, duplicate username,
   invalid password) and `utilities/reset_password.py` (success, unknown user,
   invalid/inactive password); these currently hit the `password_checks`
   unpack bug.
5. **Viewer/report helpers** (`viewer_tools.get_*` and `download_*`) against
   seeded rows. Cover empty tables, invalidated rows, missing files, malformed
   `files` strings, and parent-history branches.
6. **Web routes** with `client` / `auth_client`: every route’s GET, anonymous
   redirect, invalid input, not-found branch, and success path. Assert DB side
   effects, not just status codes. This must also reach the non-route
   `app.py` helpers (`process_data`, `_row_to_sensor_dict`,
   `get_table_data_dict_with_parent`, DCA JSON/lineage formatters) either
   through the route or with direct tests.
7. **External integrations**: `rhapi` with mocked sessions, `batch_sensor_qc`
   with a fake `rh`, DCA upload/detach with patched submodule functions.

### 5.3 What “covered” means here

A route test is not coverage if it only asserts `200`. For every mutation
assert at least one of:

- the inserted row and its FK/status/used fields;
- the absence of a row on validation failure;
- where the route records an elog (all workflow `save_*` inserts; not every
  action route does), exactly one `ElogTable` row with the expected
  action/table/row id;
- the expected file on disk and the stored filename string;
- the redirect target and flashed category.

For read routes assert the distinguishing payload marker (a table name, a
sensor label, a rendered form action, an empty-state message), not the whole
HTML page.

For error branches assert the flash category, status/redirect, and that no
unexpected rows were committed. Many savers commit internally, so a later
failure can leave temp/datetime rows behind; tests should document that
behavior rather than assume transactionality.

### 5.4 Known coverage blockers and latent defects

Audit these before declaring 100%. Do not silently “fix” behavior that a task
did not ask to change; add a regression test and make the change explicit.

- `utilities/save_files.py`: `save_multi_files` has a second, identical
  `except Exception` block after the first one returns; the second block is
  unreachable. Coverage will flag it. Remove the dead block as part of the
  cleanup, then test the real failure path.
- `app.py::inventory`: a second `return render_template(...)` after the real
  return is unreachable.
- `utilities/viewer_tools.py` defines `compress_consecutive` twice. The later
  definition wins, so the first body can never run and cannot be covered.
  Remove the dead definition before the 100% gate.
- `app.py::status_update`: when `category` is unknown, the fallback uses
  `workflow_name`, which is not defined in that scope. That branch raises
  `NameError` instead of flashing “Invalid category”. Add a regression test
  and fix the name.
- `app.py::toggle_used`: `table_model.query.get(entry_id)` is not checked for
  `None`; a missing row raises `AttributeError` on `entry_record.comment`
  instead of flashing “not found”. Pin the current behavior before fixing.
- `utilities/create_dict_using_forms.py::get_dict_needle_metrology_cli`:
  `top_csv_file`, `bottom_csv_file`, and `files` are assigned once with
  trailing commas / as locals, then recomputed in `data_dict`. The first
  assignments are dead and each upload is saved twice. Test the side effect
  before changing it.
- `utilities/add_user.py` and `utilities/reset_password.py`: both unpack the
  return of `password_checks`, which returns `None` on validation failure.
  The failure path raises `TypeError` instead of reporting the validation
  error.
- `app.py::get_port`: assumes `utilities/user_port.json` exists and calls
  `os.popen("whoami")`. Tests must patch it or provide the file; do not make
  the app depend on a shell in tests.
- `app.py` `utility_processor`: assumes `services/cron_time.conf` is present
  and non-empty. This is why every route fixture needs the `services` symlink.
- `app.py::create_batch`: reads `received_date` but never uses it. If the
  product expects it persisted, that is a behavior change, not a test fix.
- `workflow_model_map` key `"Noise Test GIPHT"` vs the `add_data` branch
  `"Noise Test Gipht"`. Route tests that start at `add_data` and then call a
  workflow action will expose this.
- `ModuleFinalTable` repeats `status` and `status_history` declarations. The
  second wins; there is no duplicate column at runtime. Do not encode the
  duplicate in fixtures.
- Public file/download/API routes listed in §3.3 are an access-control
  decision. Test the current contract; do not add auth as a drive-by.

---

## 6. Test style and review checklist

- One behavior per test; descriptive names such as
  `test_add_data_kapton_gluing_rejects_used_sensor`.
- Prefer `pytest.mark.parametrize` for workflow-name dispatch, status values,
  sort orders, and filter operators.
- Keep expected values literal; do not recompute them with the function under
  test.
- Use `follow_redirects=False` when asserting the redirect target; use
  `follow_redirects=True` only when asserting flashed content on the
  destination page.
- Assert `ElogTable` side effects wherever the route or saver calls
  `save_elog_to_db`.
- Reset module globals (`parsed_data`, lookups, `DATA_DIRS`) in a fixture when
  a test touches potato import.
- Never leave a `tmp_path` DB engine attached to the global app after a test;
  dispose it in fixture teardown.
- No network, no real CERN credentials, no real `/potatodata`, no writes to
  the checked-out `DATABASE/DB/nisers.db`.
- If a test needs a new production seam (for example a path constant moved to
  config), make the smallest seam and add a test for the new default.
- Before yielding a change: run the targeted test, then the full suite and the
  coverage gate. A compiling app or a single passing route is not proof.

### 6.1 Minimum route matrix

Use the same minimum matrix for every route group; add the row-specific cases
called out in §3.4 and §5.2.

| Route group | Required cases |
|---|---|
| Public entry (`/`, `/login`, `/nologin`, `/secret`) | GET anonymous; POST login with valid, invalid, inactive, and open-redirect `next`; authenticated user hitting `/login`; logout clears session. |
| Authenticated pages (`/home`, editors, viewers, pipelines, summaries, inventory, QC dashboard) | Anonymous request redirects to login with `next`; authenticated GET on an empty DB; authenticated GET after seeding representative rows; missing entity where the route takes an ID. |
| `/add_data` | GET for every `workflow_name`; POST invalid form; POST success for every saver; unknown workflow; duplicate material ID; used/invalid parent excluded from choices. |
| `/visual_inspection_data` | GET per material type; POST invalid; POST success for each V-table; unknown material type. |
| `CLI_*` forms | GET; invalid POST; success POST; file upload; missing parent ID. |
| `/edit_entry` | GET existing; POST comment/file; missing row; invalid form; unauthorized/anonymous. |
| `status_update` | GET; POST valid status; POST same status rejected; file append; unknown category (currently `NameError`); missing row. |
| `toggle_used`, `invalidate_entry` | Success (toggle/comment/elog, invalidate/lineage); missing row; already-invalid row; invalid category; anonymous. |
| `bulk_detach`, `detach_part`, `detach_part_dca_upload`, `attribute_dca_upload` | GET form; POST success; missing row/part; invalid part for parent; DCA submodule patched; partial failure. |
| `ready_for_encapsulation`, `upload_module_encapsulation_glue_height_test`, `mark_uploaded_noise_test_gipht`, burn-in start/stop/mark-uploaded | Success; missing parent; duplicate run/slot; stop before start; repeated stop; file/flag side effects. |
| `disassemble_entry` | Known workflow/entry; unknown workflow; missing entry; child detach behavior; anonymous access (currently allowed). |
| `preview_*` and `confirm_*` upload routes | GET preview with valid and missing entry; POST confirm with file and empty file; invalid parent; saved path. |
| `module_pipeline`, `sensor_pipeline`, `skeleton_pipeline`, `inventory`, `cp_summary` | Empty DB; one row per step; damaged/invalid/used combinations; missing optional parent; date ordering. |
| `sensor_summary*`, `module_summary*`, APIs | Empty DB; known name; unknown name; rows with invalidated ancestors (lineage text); JSON shape for APIs. |
| `show_database_table` | GET; table/id/invert parameters; unknown table fallback; empty result. |
| `query_db` | GET; valid SELECT; SQL error; non-SELECT and multi-statement input rejected by `is_safe_select_query`. |
| `module_enotes` | Empty; seeded; no selected module; selected module with no comments; malformed timestamps. |
| `/potato_viewer`, `/run_potato_import`, `/full_reset_potato_table` | Empty; seeded; import success/failure; lock held; reset success/error (GET mutates); malformed potato file. |
| `/create_batch` | POST with patched DCA login/pipeline; success; duplicate batch; network failure; no credentials; missing batch ID. |
| `/api/fetch-local-db` | POST with patched `sync_local_database`; success summary; per-sensor skip/error; empty pending set; sync exception -> 500. |
| `/api/visual-inspection/upload` | Authenticated success; anonymous; missing sensor; bad extension; append to existing visuals; comment append. |
| `/sensor_qc_dashboard`, `/sensor_qc_file` | Empty; seeded; missing file; path traversal attempt. |
| File/download/blueprint routes | Existing file; missing file; unsafe path; anonymous behavior per §3.3. |
| `/parent-history/<category>` | Known category with history; empty history; unknown category; invalidated ancestors. |

Add `test_every_endpoint_is_in_the_manifest`: iterate
`app.url_map.iter_rules()`, drop `static`, and compare against an explicit
set maintained in the test suite. This does not prove behavior coverage, but
it fails immediately when a route is added without at least one test case.

## 7. Source-of-truth symbols

When in doubt, read these definitions rather than guessing:

- Schema and relationships: `database_tables.py` (`db.Model` classes).
- Workflow/form dispatch: `app.py` (`workflow_model_map`, `TABLES`,
  `FORM_MAPPING_VISUAL_INSPECTION`, `add_data`).
- Form definitions and validators: `forms.py`.
- Dict converters: `utilities/create_dict_using_forms.py`.
- Persistence/lineage: `utilities/save_dict_to_db.py`,
  `utilities/parentage_map.py`, `utilities/primary_part_map.py`.
- Selection queries: `utilities/list_service.py`.
- Raw-SQL read models: `utilities/viewer_tools.py`,
  `workflow_viewer.py`.
- File uploads: `utilities/save_files.py`, `utilities/dca_upload.py`.
- Cron/next-run parsing: `utilities/nextcrontime.py`.
- DCA batch/plot logic: `batch_sensor_qc.py`.
- SSO/HTTP: `rhapi.py`.
- Uploaded-resource serving: `routes/resources_endpoints.py`.
