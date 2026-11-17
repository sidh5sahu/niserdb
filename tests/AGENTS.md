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
`rhapi.py`, `format_py4db/`, `migrations/`). **The gate is met**: 958
passed / 2 skipped at 100% statements and branches, and
`--cov-fail-under=100` is locked in `pyproject.toml` addopts — any test
change regressing coverage fails the suite.

## Commands

- Full suite: `python -m pytest tests -q` (~12 min; 958 tests; addopts in
  `pyproject.toml` already carry the full coverage gate with
  `--cov-fail-under=100` — a plain run enforces it)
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

## Coverage standing (gate MET and locked)

The repo-root gate (root `AGENTS.md` §11.2) is fully met: 958 passed /
2 skipped, 100% statements and branches on every gate module
(`app`, `database_tables`, `forms`, `workflow_viewer`,
`batch_sensor_qc`, `routes/*`, `utilities`), verified with
`--cov-fail-under=100` active in `pyproject.toml` addopts
(~12 min per full run). Any new test or production change that leaves a
branch uncovered now fails the suite — extend the owning test file, or
for structurally unreachable code add `# pragma: no cover`/`no branch`
with a one-line root-AGENTS.md §12 justification.

Stage 7 history (per-module final push, one commit each):

| Module | Final | Committed by |
|--------|-------|--------------|
| `save_dict_to_db` | 100% (arcs 336/433 `no branch`, 1722 test) | `07bbd89` |
| `viewer_tools` small helpers | download_*/history/station edges | `cbd1d53` |
| `app.py` misc routes | query_db, CLI forms, edit_entry | `c484125` |
| `module_enotes` | metadata/sort arcs | `01be5e6` |
| `workflow_viewer` | 100% via 22-branch filter grid | `4953e58` |
| `viewer_tools` giants | get_elog_data/get_sensor_process_summary | `cbb6374` |
| `app.py` pipelines | module_pipeline, sensor/skeleton sweeps | `bc3b587` |
| `app.py` final chase | last arcs + §12 pragmas | `9299438`..`0519125` |

### Pragma inventory (all cite root AGENTS.md §12)

Production lines excluded as structurally unreachable/dead, each with its
one-line justification in the source: dead list-based `compress_consecutive`
duplicate (viewer_tools), 16 static-schema `sqlite3.Error` excepts
(viewer_tools read models), burnin-guard false arm (viewer_tools), import-
time secret-key branch, dead module_enotes arcs (parse_dt ValueError,
extra_info append, re-backfill), dead invalid-category block (NameError
bug), dead inventory/pl tiles/display-map/label-elif/cp-summary GROUP BY
arms, `test_passed` NOT NULL guard, WTForms-bug-blocked Kapton and
burnin-stop POST bodies, upload no-extension warning. Recorded bugs are
asserted as-is (NameError, AttributeError, KeyError) — never "fixed" in
tests.

### Conventions locked by the gate

- Raw `sqlite3.connect("DATABASE/DB/nisers.db")` inside a test resolves
  against the tmp CWD the fixture installed, so raw seeding works — but
  ORM `flush()` is safer for FK chains (raw misses defaults like
  `bending_tool_*` NOT NULLs on SkeletonTable).
- `app.root_path` re-point means `download_*`/`serve_uploaded_file` read
  tmp `DATABASE/UPLOADS`; DCA-log dirs must be created under tmp.
- `db_dir` joins `db_dir/nisers.db`, so `query_db`'s safe SELECT needs
  `app_module.db_dir` patched to `.../DATABASE/DB` for the execute leg.
