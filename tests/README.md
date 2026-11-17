# NISER Tracker — tests/ README

Human-readable guide to the test suite. Pair this with `tests/conftest.py`
(canonical harness), `tests/factories.py` (shared seeding), `tests/AGENTS.md`
(conventions & conventions history) and `pyproject.toml` (locked gate).

The objective is two-fold: give a new **human** developer a fast on-ramp, and
give an LLM agent a stable contract description that matches the committed
tests exactly.

## 1. Layout & running

All tests live in this directory (`tests/`):

```
tests/
  conftest.py          canonical pytest harness (app_env / client / auth_client fixtures)
  factories.py         shared FK-chain seeding (see §4)
  AGENTS.md            conventions, pragma inventory, getting-to-100% history
  *.py                 one or more test files per production module
```

Run everything:

```bash
# from the repo root
source setup.sh
/opt/omp-venv/bin/python3 -m pytest tests -q   # 958 passed / 2 skipped (~12 min)
```

Because `pyproject.toml` addopts contain `--cov-fail-under=100`, a plain run
also verifies **100% branch coverage** on every gate module:

```
app database_tables forms workflow_viewer batch_sensor_qc routes utilities
```

If a change regresses coverage, pytest exits non-zero. Per the root
`AGENTS.md`, permanent test changes never "work around" production bugs;
structurally unreachable code is excluded with `# pragma: no cover` / `no
branch` plus a one-line comment citing root `AGENTS.md` §12.

## 2. Why the suite is built this way

### 2.1 Raw-sqlite read models are exercised via real rows, not mocks

`workflow_viewer.py` and `utilities/viewer_tools.py` read data through raw
`sqlite3` against `DATABASE/DB/nisers.db` (process CWD relative). The conftest
chdirs each test to its own `tmp_path` and creates `DATABASE/DB/` there, so
tests insert real rows through the same code paths the Flask handlers read,
then assert against the rendered HTML / returned dicts.

### 2.2 Faked upstream libraries (`format_py4db`, etc.)

Routes that call `format_py4db.IVcsvProbeStation` / `format_py4db.updateAttribute`
etc. cannot hit the real DCA upload service in CI. Those imports happen **inside**
route handlers (`from format_py4db.XYZ import ...`), so tests stub them by
installing a fake module into `sys.modules` **before** the handler imports it:

```python
mod = types.ModuleType("format_py4db.updateAttribute")
mod.updateAttribute = FakeAttr
monkeypatch.setitem(sys.modules, "format_py4db.updateAttribute", mod)
```

The fakes return real on-disk fixture CSVs/logs under
`DATABASE/UPLOADS/dca_logs/<workflow>/` so the handler's `is_success(logFile)`
logic runs end-to-end. Examples: `test_confirm_uploads.py` (sensor IV),
`test_confirm_uploads2.py` (gluing / needle metrology / hybrid gluing / pull
test).

### 2.3 Monkeypatching boundaries

Dependencies are patched **at the boundary the code actually imports them from**,
never deep in internals:

| Boundary | Example test | Why |
|---|---|---|
| commit → raise | `test_save_dict_to_db6.py` | failure tail |
| makedirs → raise | `test_app_final_chase.py` | upload OSError → 500 |
| os.path.exists → F | `test_app_final_chase.py` | cleanup false leg |
| os.open → raise | `test_app_final_chase.py` | potato lock-failure leg |
| import_potato_data → R/None | `test_app_final_chase.py` | redirect legs |
| get_current_user_id | `test_save_dict_to_db*.py` | decoupled from request |
| updateAttribute | `test_pipelines2.py` | WBEH upload attribute legs |

### 2.4 Why so many `test_*.py` parts

Coverage was built incrementally (see `tests/AGENTS.md`). Once a function's
happy path is covered, the remaining branches are per-family (e.g. every
`add_data` workflow), per-parameter (every `workflow_viewer` filter/sort), or
per-exception (every `sqlite3.Error` tail on a static schema). Splitting into
numbered parts kept every commit independently green and every diff reviewable.
There is no semantic rule to the numbers — they are chronology, not categories.

## 3. Shared harness (`conftest.py`, `factories.py`)

### 3.1 `conftest.py` — `app_env` fixture

Every test that touches the DB or routes uses `app_env`:

* `monkeypatch.chdir(tmp_path)` — raw-sqlite paths resolve against the isolated
  tmp `DATABASE/` tree
* Creates `DATABASE/DB/`, `DATABASE/UPLOADS/`, symlinks `services/` from the repo
  root
* Re-points `app_module.db.engines[None]` at a fresh SQLite file
  and runs `db.create_all()`
* Re-points `app.root_path` and the Jinja loader so uploads/templates resolve
  against tmp / repo templates

Always prefer `app_env` over constructing the app yourself.

### 3.2 `factories.py` — `seed_full_chain(app_env)`

Builds one complete FK graph (User / DateTime / TempHumiDew / Station / MRC /
Sensors / Jigs / Glues / Gluing rows / Skeleton / HybridGluing). Returns plain
id dicts (ORM objects detach after the context closes). `seed_parents(app_env)`
builds the common chain only. Extend `factories.py` rather than reseeding inline
whenever a new workflow family needs parents.

## 4. Multi-part test file summary

Multiple `test_*.py` files share a production module. Each part is a separate
git commit covering the remaining uncovered branches of that module.

| Module | Test file | Covered there |
|---|---|---|
| `app.py` | `test_add_data_post.py` | `/add_data` POST per family: 302 + row |
| | | + used flags |
| | `test_add_data_forms.py` | `add_data` GET: every workflow branch |
| | | 200, no crash on empty choices |
| | `test_app_helpers.py` | `process_data`, `query_db`, `get_port` |
| | | CSV helpers, `_plot_combined`, view-button |
| | | redirects, Material Receiver POST failure |
| | `test_app_misc_routes2.py` | `query_db` safety legs, `show_database_table` |
| | | CLI forms, `edit_entry`, `status_update` |
| | | file-upload leg, `preview_sensor_iv`, |
| | | `mark_uploaded_*`, attribute dca |
| | `test_app_final_chase.py` | last app.py arcs: `query_db` execute tail, |
| | | stations past-end page, burnin-all legs, |
| | | bulk_detach missing names, `_read_xy` empty |
| | | CSV, `full_reset_potato_table` lock legs |
| | `test_workflow_routes_extra.py` | module_enotes/downloading, parent-history |
| | | viewer summary routes |
| | `test_workflow_routes3.py` | disassemble, mark_uploaded_burnin, |
| | | bulk_detach route tails |
| `database_tables.py` | `test_database_tables.py` | model definitions / ORM |
| | | mappings |
| `forms.py` / `test_forms.py` | `test_forms.py` | field / choice validation |
| | `test_cli_forms.py` | CLI form variants |
| | `test_add_data_forms.py` | `add_data` GET rendering per workflow |
| `workflow_viewer.py` | `test_workflow_viewer.py` | every branch: empty + |
| | | seeded DB |
| | `test_workflow_viewer_sweep.py` | parameter sweeps per workflow |
| | `test_workflow_viewer_grid.py` | filter/sort/pagination grid |
| `routes/*` | `test_file_routes.py`, | `/download/*`, DCA state routes |
| | `test_dca_state_routes.py`, | |
| | `test_auth.py` | auth / login flows |
| `utilities/save_dict_to_db.py` | `test_save_dict_to_db.py` | core helpers: |
| | | datetime / THD / elog / |
| | | lineage propagation |
| | `test_save_dict_to_db2.py` | `save_visual_data_to_db` + one saver |
| | | per workflow family |
| | `test_save_dict_to_db3.py` | remaining `save_*_data` on full FK graph |
| | `test_save_dict_to_db4.py` | deep-chain save families |
| | `test_save_dict_to_db5.py` | potato internals: `_parse_ts`, |
| | | diff-array, file-lookup branches |
| | `test_save_dict_to_db6.py` | commit-failure tails, comment-append, |
| | | Attach/Detach heritage |
| `utilities/viewer_tools.py` | `test_viewer_tools.py` | raw-sqlite read models |
| | | + pure helpers |
| | `test_viewer_tools_seeded.py` | every getter against seeded rows |
| | `test_viewer_tools_files.py` | every `download_*` helper (hit + 404) |
| | | `split_module_name` misaligned-name |
| | `test_viewer_tools_summary.py` | `get_sensor_process_summary`, |
| | | `get_elog_data`, corrupt-DB except |
| `utilities/list_service.py` | `test_list_service.py` | `build_filters`, |
| | | `fetch_tuples` |
| | `test_list_service2.py` | FK helpers, array helpers, `dca_upload` |
| create_dict_using_forms.py | `test_create_dict_using_forms.py` | dict |
| | | builders with `SimpleNamespace` |
| | `test_create_dict_using_forms2.py` | remaining dict builders |
| | `test_create_dict_using_forms3.py` | remaining builders |
| `batch_sensor_qc.py` | `test_batch_sensor_qc.py` | CLI `__main__`, plot |
| | | single-series |
| | | per-sensor error path |
| `password_utils.py` / | `test_password_and_dew_point.py` | `__main__` |
| / `nextcrontime.py` / `reset_password` | | dew-point math |
| | | checks, user scripts |
| Single-part coverage: | `test_admin_and_misc.py`, | — |
| | `test_save_files.py`, `test_viewer_routes.py`, | |
| | `test_workflows_write.py` | |

## 5. Writing a new test

* Use `app_env` fixture; never construct `app` directly.
* Seed via `factories.seed_full_chain(app_env)` then commit.
* Raw inserts go through `sqlite3.connect("DATABASE/DB/nisers.db")`
  **after** the ORM commit to avoid "database is locked".
* On rendered pages use `auth_client.get(...)` and assert `200` plus
  visible text / row in `resp.data`.
* For faked DCA components stub `format_py4db.*` via `sys.modules`
  before the handler imports it; write real fixture CSVs/logs under
  `DATABASE/UPLOADS/dca_logs/<workflow>/`.
* Never "fix" a test to make a recorded production bug pass
  (root AGENTS.md §12: `status_update` NameError, `burnin_test_stop`
  AttributeError, `module_final` sort KeyError).
  Assert current behavior, e.g. `pytest.raises(...)`.
* Run `black tests/` then `flake8 tests/ --extend-ignore=E501,W503,E203,E402`;
  `pytest tests -q` enforces `--cov-fail-under=100`.
* Commit on `agent/...` branches: one logical change per commit,
  explicit `git add <path>`, never user files (`plans/`,
  `requirements-dev.txt`, `templates/error.html`).
