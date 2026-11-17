# DOCSTRING_QUESTIONS

Open questions and suspected bugs recorded during the docstring campaign on
`agent/docstring`. Nothing here was changed; all behavior is documented as
coded. Line numbers refer to the post-campaign files.

## database_tables.py

- **ModuleFinalTable duplicate `status` declaration** — `status` and
  `status_history` are each declared twice; the second declaration shadows
  the first (identical types, so behavior is unaffected, but the first lines
  are dead code). Was the duplicate meant to be removed?
- **NeedleMetrologyTable duplicate `user_id`** — declared first as a plain
  `Integer` (no FK), then re-declared as `ForeignKey("UserTable.id")`. The
  FK declaration wins; the raw-Integer line is dead and misleading.
- **PotatoTable `dca_upload_flag` nullable** — every other table declares it
  `Boolean, nullable=False, default=False`; PotatoTable uses
  `nullable=True` with no default, so NULL rows exist and `is False`
  comparisons miss them. Is NULL intended as "state not yet tracked"?

## utilities/save_dict_to_db.py

- **`save_visual_data_to_db` duplicate DateTimeTable insert** — calls
  `save_datetime_to_db(...)` a second time inside a `print()` (the first
  inserted row is the one actually used), inserting a duplicate
  DateTimeTable row on every visual-inspection save. Debug leftover?
- **`save_module_final_data` orphaned DateTimeTable row** —
  `save_datetime_to_db` commits its own insert, so a later
  `strptime` failure on `production_date` leaves the just-inserted
  DateTimeTable row orphaned (the rollback only catches the second path).
- **Glue/Bond Wire zip truncation** — `material_ids` and `expiry_dates` are
  assumed to be equal-length lists; a mismatch silently zips to the shorter.
- **`import_potato_data` dead `extend`** — `existing_files.extend(new_files)`
  is followed by `new_files = []` before any processing; the extend is
  dead code.
- **`eval()` model resolution** — parentage_map/primary_part_map model-name
  strings are resolved via `eval()`; works today but fragile against
  shadowed imports.
- **Table-name casing** — `"NoiseTestGIPHTTable"` string used in
  `file_from_which_test` vs actual class `NoiseTestGiphtTable` (works only
  because of matching/case-insensitive lookup paths — verify if refactored).
- **`save_elog_to_db` argument name** — `table_rows` is actually a single
  row id (int), not multiple rows; naming-only, behavior documented as
  "id of the affected row".
- **Fixed during the campaign (factually wrong existing docstrings
  rewritten)**: `save_batch_results_to_db` (listed non-existent params),
  `propagate_child_heritage` (non-existent arg, lowercase action names),
  `save_burnin_test_stop_data` (wrong key `run_id`; actual key is
  `primary_id`, verified against the app.py caller).
- **Observation only**: `noise_test_diff_array` matches with a hard-coded
  ±300 s window; both diff-array helpers return (left-index, right-index)
  tuples — orientation documented explicitly.

## utilities/create_dict_using_forms.py / batch_sensor_qc.py

- **`get_dict_needle_metrology_cli` double-save** — locals
  `top_csv_file`/`bottom_csv_file`/`files` are computed but the returned
  dict re-invokes `save_single_file`/`save_multi_files`, writing every
  upload twice and discarding the locals. Suspected unintended.
- **`get_dict_sensor_gluing_form` cooling point 6 branch** — when
  `stump_bridge_gb_id` is empty, the error is appended but no early
  `return None` follows that branch's first `if`; execution falls through.
  Possibly a missing early return.
- **batch_sensor_qc module docstring staleness** — prose says max-point
  selection is "highest |V| last row" but active code uses
  `np.abs(i_arr).argmax()` (the |current| max); the |V| variant exists only
  in a commented-out block. Also says `RECORD_LASTUPDATE_USER` is used as
  received time; the constant actually used is
  `RECORD_LASTUPDATE_TIME`. Both left as-is.

## utilities (small modules)

- **`password_checks` case-sensitivity hole** (utilities/password_utils.py) —
  containment test uses `n in plain_password.lower()` without lowercasing
  `n`, so an uppercase letter in the username defeats the check. Returns
  `None` on failure (no exception).
- **`add_user` / `reset_password` unpack None** — both unpack
  `password_checks`' result without a None check, so a failed validation
  crashes with `TypeError: cannot unpack non-iterable NoneType`.
- **`reset_password` re-activates users** — the update dict also sets
  `is_active: True`, silently re-activating a deactivated user. Intended?
- **`ValueError(Ellipsis)`** (utilities/list_service.py, `fetch_array`) —
  the raised message is the literal `...`, producing a useless error.
- **`fetch_foreign_key_tuples` assumes PK named `id`** — joins on
  `related_alias.id`; models with a differently-named PK would fail.
- **Cron 0=Monday** (utilities/nextcrontime.py) — `day_of_week` follows the
  Python `weekday()` convention (0=Monday), unlike standard cron
  (0=Sunday). Intentional divergence; callers must use 0=Monday.
- **Unreachable duplicate `except`** in `save_multi_files`
  (utilities/save_files.py) — already known from AGENTS.md; no action.

## utilities/viewer_tools.py / workflow_viewer.py

- **Duplicate `compress_consecutive`** — a dead list-based variant
  (self-marked `# pragma: no cover`, "no caller anywhere in the repo") is
  shadowed by the entries-based variant used by `get_part_history_table`.
  Should the dead duplicate be removed?
- **`get_undetached_ids` UnboundLocalError path** — `results` is only
  assigned inside `try`; on `sqlite3.Error` the `return results` would
  raise UnboundLocalError. Marked unreachable by pragma; documented as
  coded.
- **`_paginate_list` unreachable branch** — `if per_page is None or
  per_page <= 0` carries an existing `# pragma: no cover -- unreachable`
  comment (a None per_page raises earlier). Documented only for the
  0/negative "show everything" behavior.

## forms.py

- **Dead form classes** — `RegisterForm`, `LoginForm`, and `ModuleData` are
  not imported by any route or template (login reads `request.form`
  directly; `LoginForm` fields don't even match the posted fields). Delete
  or future feature?
- **`SensorIVTest.station` naming** — the non-CLI `SensorIVTest` names its
  station field `station` while every sibling form uses `station_id`
  (pre-existing inconsistency, unchanged).
- **CLI variants are single-ID** — the campaign brief claimed `*CLI` form
  variants accept "multiple comma-separated IDs"; in reality all five CLI
  dict-builders resolve a single typed value via DB lookup and raise
  `ValueError` otherwise. Only `BulkDetach` and the Material Receiver's
  `material_ids_raw` handle comma-separated lists. Docstrings state
  single-ID-per-submission.

## Process notes (git)

- One commit (`8b18d23`) re-commits a teammate's `app.py` docstring
  (preview_sensor_gluing) byte-identically after a `git reset --soft` race;
  verified identical to the dropped original (`e1c231c`).
- One commit message typo on `cp_summary` was fixed by amending the agent's
  own commit; one follow-up commit restored a `print` line temporarily
  swallowed by an edit-tool slip (net diff verified docstring-only).
- A few early routes/list_service commits bundle multiple small objects
  because splitting would have required rewriting shared history
  (forbidden).
