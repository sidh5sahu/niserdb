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
- **save_* datetime contract**: most savers pass `working_datetime` to
  `save_datetime_to_db` (str or datetime OK), but the ones calling
  `propagate_parent_lineage` do `.replace("T", " ")` — those need the
  string form `"YYYY-MM-DDTHH:MM"` (see test_save_dict_to_db4.py).
- **/add_data POST choice pools** are filtered rows (unused/valid), so each
  family validates only against *unconsumed* rows; `postworld` in
  test_add_data_post.py seeds a second gluing/skeleton pair for this.
  Module ids must match `^2S_18_[56]_NIS-1\d{4}$`; `module_spacing` only
  accepts the "1.8mm" choice. Multipart file tuples are
  `(BytesIO, filename, mimetype)` — filename first crashes.
- **runpy `__main__` tests**: patch module attributes *after* import but
  call `runpy.run_module(..., run_name="__main__")`; for modules that
  import at their top (e.g. `batch_sensor_qc` imports `RhApi`), patch the
  attribute in the *source* module (`rhapi.RhApi`), not the fresh copy.
- **get_dict_sensor_gluing_form** compares `form.cooling_point.data` (str)
  with the module-id segment — module id and cooling_point must agree, and
  ids like `2S_18_5_NIS-33333` fail the regex (needs `NIS-1XXXX`).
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

## Getting to 100% branch coverage

The repo-root gate (root `AGENTS.md` §11.2: 100% branch of `app`,
`database_tables`, `forms`, `workflow_viewer`, `batch_sensor_qc`, `routes`,
`utilities`) is **not met**. Current standing, from the latest full run:

| Module | Cover | Missing mass |
|--------|-------|---------------|
| `database_tables.py` | 100% | done |
| `forms.py` | 100% | done |
| `routes/` | 100% | done |
| `parentage_map`, `password_utils`, `primary_part_map` | 100% | done |
| `calculate_dew_point`, `dca_upload` | 100% | done |
| `nextcrontime` | 100% | done (incl. `__main__` + comment-line skip) |
| `save_files` | 100% | done (no-extension names, date-dir request files) |
| `list_service` | 100% | done (sort=False, fetch_available_ids edge arcs) |
| `create_dict_using_forms` | 100% | done (sensor-gluing validation branches, |
|  |  | choice builders vs seeded DB, skeleton-test builders) |
| `add_user` / `reset_password` | 100% | done (`__main__` blocks + both |
|  |  | error handlers) |
| `batch_sensor_qc` | 100% | done (CLI `__main__`, plot single-series, |
|  |  | per-sensor error path) |
| `workflow_viewer` | ~55% | per-branch ``else`` filter/sort/paging |
|  |  | sub-branches; `_render_paginated` URL building |
| `viewer_tools` | ~51% | deep read-model SQL else-branches, |
|  |  | dca-logfile URL builders, history edge cases |
| `save_dict_to_db` | ~74% | material receiving branches, potato |
|  |  | import/refresh lookups beyond basic run, |
|  |  | assorted saver except-tails |
| `app.py` | ~54% | all `preview_*` / `confirm_*_upload` |
|  |  | routes beyond sensor IV, skeleton |
|  |  | disassemble happy path, detach/bulk |
|  |  | happy paths, burnin mark-uploaded happy |
|  |  | paths, `sync_local_database`, DCA-logs |
|  |  | serving routes; `/add_data` POST |
|  |  | families are done (test_add_data_post.py) |

### Why it has not been done yet

1. **FK-graph cost, not code-path difficulty.** Most uncovered lines are
    `db.session.add(Model(...))` bodies whose rows require the *entire*
    parent chain (Sensor -> Gluing -> Skeleton -> Module...) to exist
    first. The harness already has `seed_parents` + the `world` fixture
    building the common chain; extending `world` with a wired
    SensorGluing -> HybridGluing -> ModuleFinal chain unlocks roughly
    a dozen `save_*` families in one sweep (~15% of `save_dict_to_db`).
1. **Session/context costs slow progress** (see Gotchas above): every
    `save_*` needs the *commit-before-context-switch* pattern, so each new
    family costs a debug cycle for NOT NULL/FK violations - SQLite reports
    them one column at a time.
1. **Branch combinatorics** in `workflow_viewer` / `viewer_tools`: each
    read model has filter/sort/page/dca-log sub-branches. Only the
    bare-branch is covered per workflow; parameters need per-branch test
    runs with seeded rows exercising each conditional.
1. **`app.py` verbosity**: ~2,100 statements, 632 branches; the biggest
    single win is POST-driven `add_data` per workflow family (valid and
    invalid multipart per family), plus the `format_py4db`-stub confirm
    routes beyond sensor IV (one stub pattern already proven in
    `test_confirm_uploads.py`).

### The order to do it

1. **Extend `world` (test_save_dict_to_db3.py) with a full chain**:
    SensorGluing, then HybridGluing (with skeleton link), then the
    PullTest / WireBonding / Encapsulation rows, and finally ModuleFinal.
    Closes most of `save_dict_to_db.py` (~51% to ~85%) and pre-seeds data
    for the `app.py` route tests that need those tables populated.
1. **POST happy paths for `/add_data`** per workflow using the seeded
    chain from the first list item (valid multipart per family; invalid is already
    covered via `pytest.raises` where applicable). Closes the `app.py`
    bulk.
1. **`preview_*` + `confirm_*_upload` routes**: reuse the
    `test_confirm_uploads.py` `sys.modules` stub pattern for the remaining
    probes (sensor gluing, needle metrology, hybrid gluing, pull test).
1. **`workflow_viewer`/`viewer_tools` parameter sweeps**: parametrize the
    existing `/workflow_viewer` route test over `sort_by`, `order`,
    `page`, `per_page`, `id`, `user` filters per workflow name (seed rows
    created there drive the non-empty branches).
1. **`sync_local_database`** in `app.py`: needs `login_dca` monkeypatched
    at the `app` module boundary plus a fake batch result set; modeled
    after `test_batch_sensor_qc.py`.
1. **`__main__` blocks**: cover where reachable (`sys.argv` monkeypatch,
    stdin via `monkeypatch.setattr("builtins.input", ...)`); otherwise
    `# pragma: no cover` with a one-line comment citing root AGENTS.md
    section 10 - e.g. the duplicated `except` in `save_multi_files` is
    genuinely unreachable dead code.
1. Only after the steps above report 100%: flip `--cov-fail-under=100` into
    `pyproject.toml` addopts and commit as the final gate-lock commit.

Estimated remaining effort: steps 1-2 dominate; once `world` carries the
full assembly chain, the rest are mechanical per-file additions.
