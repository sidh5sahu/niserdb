# Tests — NISER Tracker Local Database

Pytest suite for the Flask + SQLAlchemy/SQLite application. Started from zero;
see the repo-root `AGENTS.md` §11 for the canonical harness and coverage-gate
decisions this suite implements.

## Running

```bash
# full suite (~4 min, 430+ tests)
python -m pytest tests -q

# with the coverage report (AGENTS.md §11.2 target modules)
python -m pytest tests -q \
  --cov=app --cov=database_tables --cov=forms --cov=workflow_viewer \
  --cov=batch_sensor_qc --cov=routes --cov=utilities \
  --cov-branch --cov-report=term-missing

# single file / single test
python -m pytest tests/test_auth.py -q
python -m pytest tests/test_workflow_viewer.py -k "each_branch" -q
```

Do **not** add `pytest-xdist` (AGENTS.md §8.6): shared module globals
(`save_dict_to_db` lookups, potato `parsed_data`) and process-CWD-relative
paths make parallel workers racy.

## Layout

| File | Covers |
|------|--------|
| `conftest.py` | Harness: isolated SQLite + CWD, fixtures
(`app_env`, `client`, `user`, `login`, `auth_client`, `ghost_login`) |
| `factories.py` | ORM seeding: `seed_user`, `seed_parents`
(User/DateTime/THD/Station/MRC chain), `seed_sensor`, `seed_jig` |
| `test_auth.py` | `/`, `/login`, `/logout`, inactive user, stale-cookie 404 |
| `test_viewer_routes.py` | Read-only route matrix: anonymous redirect,
authed 200 empty/seeded, all 13 material categories |
| `test_file_routes.py` | `/download_<folder>_file/...` (28 folder keys),
`/download`, `/get_image`, `/jsroot`, `/sensor_qc_file`, all 13 blueprint
resource routes; found/missing/inline variants |
| `test_workflow_viewer.py` | All 26 `workflow_viewer()` branches via
`/workflow_viewer?workflow_name=...`, paging/sort/filter args |
| `test_workflows_write.py` | `edit_entry`, `invalidate_entry` (soft-delete
contract), `toggle_used` (incl. None-check bug), `add_data` routing |
| `test_add_data_forms.py` | `/add_data` GET for every workflow branch
(Kapton/Noise gotchas asserted as current behavior) |
| `test_cli_forms.py` | `/CLI_HV_form`, `/CLI_IV_form`,
`/CLI_skeleton_test_form`, `/CLI_Noise_test_form`,
`/CLI_Needle_Metrology`: GET/POST valid/invalid |
| `test_confirm_uploads.py` | `/confirm_sensor_iv_upload` with
`format_py4db.IVcsvProbeStation` faked via `sys.modules` |
| `test_workflow_routes_extra.py` | `create_batch` (JSON 400/409),
`/api/fetch-local-db`, visual-inspection API, parent-history |
| `test_workflow_routes3.py` | skeleton disassemble, burnin mark-uploaded,
`bulk_detach`, `detach_part`, `/station_form` POST,
`/visual_inspection_data` |
| `test_admin_and_misc.py` | Potato import/reset routes + helpers
(`import_potato_data` machinery, lock files redirected to tmp),
`add_user`/`reset_password` functions, `/nologin`, `/secret` |
| `test_list_service.py`, `test_list_service2.py` | All 8
`build_filters` operators,
`fetch_tuples`/`fetch_available_ids`/`fetch_array`/FK helpers,
`dca_upload.is_success` |
| `test_save_files.py` | `save_single_file`/`save_multi_files`/
`save_multi_request_files`, incl. mocked `FileStorage.save` error paths |
| `test_create_dict_using_forms.py` (1-N) | Every form-to-dict builder in
`create_dict_using_forms.py`, incl. sensor-gluing validation matrix,
CLI lookup seams |
| `test_save_dict_to_db.py` (1-N) | elog/date-time/THD saves,
`update_record`, lineage propagation (`world` fixture seeds the full FK
graph), `save_batch_results_to_db` insert/update/skip |
| `test_viewer_tools.py` | `query_db` raw-sqlite seam, history parsing
(`strip_invalidated_lines`, `parse_history_entries`), read models on
empty/seeded DB, `_paginate_list`, sort helpers |
| `test_forms.py` | Every `forms.py` class via `MultiDict` (autouse app
context; SelectField choices need DB) |
| `test_database_tables.py` | Schema invariants: FK integer PKs, V-table
independence, `ModuleFinalTable` duplicate declarations, soft delete,
consumption |
| `test_batch_sensor_qc.py` | `login_dca` (RhApi monkeypatched at boundary -
never network), `process_batch` with paged fake, error paths,
`_process_sensor`, plotting |
| `test_password_and_dew_point.py` | `password_checks` rules, Magnus-Tetens
dew point, cron field parser, `primary_part_map`, `ParentageMap` |

## Harness notes (why conftest does what it does)

- **One `import app` per process** — module-level import in `conftest.py`;
  never reload or import per-test.
- **Engine swap**: fixture replaces `db.engines[None]` per AGENTS.md §8.4 and
  points `app.db_dir` at the tmp DB for raw-sqlite `query_db`.
- **`app.root_path` re-pointed to tmp**: Flask's `send_from_directory`
  resolves relative upload folders against `app.root_path` (repo root, pinned
  at import), so file-serving routes would read the repo's
  `DATABASE/UPLOADS` without this. The jinja `FileSystemLoader.searchpath`
  is re-anchored to the repo `templates/` at the same time.
- **Session semantics**: `login` stores `str(user.id)` — `user_loader` is
  `db.get_or_404(UserTable, pk)` keyed on the `id` column; storing the
  username yields the documented stale-cookie 404 (`ghost_login` fixture).
- **Detached ORM rows**: fixtures `expunge` rows before the app context exits;
  pass ids between contexts, not instances.
- **Nested app contexts** (`reset_password`, `import_potato_data`): seed rows
  must be *committed* (not just flushed) before calling code that opens its
  own context.

## Known gotchas asserted as current behavior (no production fixes)

Each of these tests cites the gotcha; if you fix the underlying bug, the test
must change with it:

- `toggle_used` None-check → `AttributeError` on missing row
- `add_data` unknown workflow → `UnboundLocalError` (no else-branch)
- `visual_inspection_data` bad `material_type` → `KeyError` (unguarded dict)
- Kapton Gluing `cooling_point.choices = [5, 6]` (raw ints) → WTForms
  render `AttributeError`
- `Noise Test GIPHT` vs `Noise Test Gipht` key mismatch → `UnboundLocalError`
- duplicate `compress_consecutive` in `viewer_tools.py` (entries version
  shadows the list version) — tested via entry dicts
- duplicate `except` in `save_multi_files` — covered via mocked save raising

## Exclusions

`rhapi.py`, `format_py4db/`, `migrations/`, `static/` are excluded from
coverage (`.coveragerc`) and are never imported for real by the suite:
`RhApi` is monkeypatched in `batch_sensor_qc`, and `format_py4db` submodule
imports inside route handlers are satisfied with `sys.modules` stubs.
