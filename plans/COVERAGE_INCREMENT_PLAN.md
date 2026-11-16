# Incremental 100% Branch Coverage Plan — Stage 5 detail (easiest → hardest)

## Context

Stages 1–4 are **done and committed** on `agent/extesive-test-coverage`
(commits 76a33bf..c63caa6): `__main__` blocks, pure-function leftovers,
`save_*` families, and `/add_data` POST happy paths. Suite: 476 tests,
~4 min, 0 failed. Overall statement coverage ~73.8%. Fresh full-run
coverage (regenerate the JSON per stage — do not trust stale files):

|Module|Cover (stmts)|Missing|Remaining mass|
|---|---|---|---|
|db_tables/forms/routes/parentage/dew_point/dca_upload/list_service/create_dict/save_files/nextcrontime/add_user/reset_password/batch_sensor_qc|100%|0|done|
|`utilities/save_dict_to_db.py`|73.9%|185|except-tails, material-receiving branches, potato internals|
|`app.py`|53.8%|932 (365 branch arcs)|ranked below|
|`workflow_viewer.py`|54.8%|318|per-branch param sweeps|
|`utilities/viewer_tools.py`|50.7%|410|getters with seeded rows|

Stage 5 scope: take `app.py` to ~75%+ and the viewer pair to ~75%+ and
`save_dict_to_db` to ~95%, leaving only stragglers for the Stage 6 gate-lock
iterate. Ordered easiest → hardest; each sub-stage is independently green and
committed atomically after black + flake8 + full suite pass. Python:
`/opt/omp-venv/bin/python3`. Do NOT stage user files (`plans/` extras,
`requirements-dev.txt`, `templates/error.html` are the user's).

## Completed stages (ledger)

- **Stage 1** — `__main__` blocks (`add_user`, `reset_password`,
  `nextcrontime`, `batch_sensor_qc` via runpy) + error handlers → all 100%;
  `save_files.py` duplicate `except` pragma'd (root AGENTS.md §12).
- **Stage 2** — `list_service` + `create_dict_using_forms` to 100%: sort and
  filter arcs, choice builders against a seeded DB, sensor-gluing validation
  branches, non-CLI skeleton-test builder.
- **Stage 3** — `tests/test_save_dict_to_db4.py` chain fixture: every
  remaining `save_*` family + `propagate_child_heritage` grandparent loop.
  Contract: `working_datetime` must be `"YYYY-MM-DDTHH:MM"` string for savers
  calling `propagate_parent_lineage` (`.replace("T", " ")`).
- **Stage 4** — `tests/test_add_data_post.py::postworld`: 13 `/add_data` POST
  happy paths (302 + row + `used` flags). `import_potato_data` and
  `upload_module_encapsulation_glue_height_test` stubbed at the `app`
  boundary. Module-id regex `^2S_18_[56]_NIS-1\d{4}$`; `module_spacing` only
  accepts `"1.8mm"`; choice pools contain only unconsumed rows.

## Per-module anchors for Stage 5 (line numbers from current HEAD; re-read before each edit)

app.py uncovered functions ranked by missing lines:
module_pipeline 3862-4518 (135), upload_visual_inspection_photo 5515-5660 (84),
add_data 1280-2450 (51 — mostly `view`-button redirects, flash-error and
GET-render tails), status_update 3707-3801 (43), module_enotes 870-977 (39),
sensor_pipeline 4866-5048 (36), mark_uploaded_burnin_all_modules 3339-3418 (33),
attribute_dca_upload 3604-3707 (33), Bulk_Detach 3418-3508 (30),
skeleton_pipeline 5048-5177 (23), query_db 1024-1079 (23), _plot_combined
5481-5515 (22), confirm_pull_test_upload 3026-3084 (21),
confirm_needle_metrology_upload 2833-2898 (21), confirm_sensor_gluing_upload
2738-2795 (20), confirm_hybrid_gluing_upload 2936-2993 (20), _sync_one_sensor
5362-5410 (22), cp_summary 4518-4584 (17), burnin_test_stop route 2450-2494 (16),
mark_uploaded_noise_test_gipht 3084-3138 (15), detach_part_dca_upload 3508-3572
(15), ready_for_encapsulation 3138-3175 (14), mark_uploaded_burnin_module
3286-3339 (13), sync_local_database 5318-5362 (11), _read_xy 5459-5481 (11),
full_reset_potato_table 5723-5782 (10), process_data 1084-1105 (9),
preview_sensor_iv 2581-2614 (8), preview_pull_test 2993-3026 (8), get_port
5177-5190 (8), _extract_assembly_max 5417-5434 (8), preview_needle_metrology
2795-2833 (7), create_batch 5247-5293 (7), _row_to_sensor_dict 5190-5229 (7),
_load_normalized_csv 5434-5459 (7), preview_sensor_gluing 2693-2736 (6),
preview_hybrid_gluing 2898-2936 (~4), edit_entry tails 2517-2576 (6).

save_dict_to_db.py missing ranges: 151-153, 199-201, 214-216, 236-238 (base
saver except-tails), 279/293/323/333/336-339/374-376 (visual+propagate error
branches), then a 3-line except-tail per saver (410..1237), 1269-1283
(material-receiving date validation), 1312-1477 (material-type list-comps),
1459-1477, 1514-1516, 1568-1570 (savers), 1719-1772 (_parse_ts formats,
refresh-lookup fast paths), 1788-1792, 1813-1823, 1858-1866 (potato parse
grade/problem-type branches and match updates).

Reusable seams (copy, never invent equivalents):
- `tests/test_confirm_uploads.py::install_fake` — `monkeypatch.setitem(sys.modules,
  "format_py4db.<Class>", stub_mod)`; log file must contain `Response code: 200`
  (or 500 for failure), written under `DATABASE/UPLOADS/dca_logs/...` in tmp cwd.
- `tests/test_add_data_post.py::postworld` and `tests/test_save_dict_to_db4.py::chain`
  — full graph fixtures, importable: `from tests.test_add_data_post import postworld`.
- `tests/test_workflow_routes3.py::seed_mr_row` — MaterialReceiving row for
  status/disassemble-style routes.
- Raw sqlite seeding pattern `tests/test_confirm_uploads.py::iv_row` (fill every
  NOT NULL column) for rows whose ORM FK graph is heavier than needed.
- multipart file tuple order is `(io.BytesIO, filename, mimetype)` — filename
  first crashes (recorded gotcha).

New shared helper (create in 5.3, commit with it): `seed_full_chain(env)` in
`tests/factories.py` returning the same id dict as `postworld` (copy its body
verbatim, minus the pytest fixture wrapper); every later sub-stage uses it
instead of importing fixture-to-fixture. Do NOT refactor existing test files
to use it — only new tests.

## Approach — sub-stages, easiest → hardest, one commit each

### 5.1 `tests/test_app_helpers.py` — app.py pure helpers + query_db + add_data tails (~30 min)

New file. Targets: process_data, query_db POST branches, get_port, _read_xy,
_load_normalized_csv, _extract_assembly_max, _row_to_sensor_dict,
_plot_combined (app.py's own copy at 5481), add_data `view`-button redirects,
add_data Material Receiver POST failure. Reuse: nothing beyond `auth_client`.

- `process_data([{"material_type": "Sensor", ...}, {...}])` → grouped dict; and
  `process_data([])` → `{}`.
- `/query_db` POST (auth_client): safe SELECT `SELECT id FROM UserTable` → 200
  with result rendered and no error; unsafe `DROP TABLE UserTable` → rendered
  `error` mentions "Only SELECT"; executable-but-invalid `SELECT * FROM Nope`
  → sqlite error string rendered. Assert via `b"error"` / absence in response
  body, and GET once asserting 200 (GET is already partially covered; harmless).
- `get_port()`, `_read_xy`, `_load_normalized_csv`, `_extract_assembly_max`,
  `_row_to_sensor_dict`: direct calls — write small CSV fixtures via
  `tmp_path` or in-cwd strings. Read each body first at app.py:5177-5515 and
  assert on documented return shapes (e.g. `_read_xy` returns x/y float lists;
  malformed line behavior = current code, do not "fix").
- `_plot_combined`: copy the call shape from
  `tests/test_batch_sensor_qc.py::test_plot_combined_single_series` (dict of
  None/`(x, y)` lists, out path under tmp; returns the out path string; None
  when both series None).
- add_data `view`-button sweep: parametrize over every workflow name in
  `workflow_model_map` (skip "Elog") — most branches `validate_on_submit()`
  fail first, so POST minimal form data from `tests/test_add_data_post.py`
  payloads plus `"view": "View"` replacing `"submit"` → assert 302 for the
  families whose handler checks `elif form.view.data`. Read each
  `elif form.view.data:` branch; for families whose form choices crash
  (Kapton Gluing `cooling_point` int-choices) wrap in `pytest.raises` with a
  docstring citing the gotcha, never "fix".
- add_data "Material Receiver" POST failure: post a form missing
  `common_data.date` (or malformed date) → 200 re-render with error_message
  (route catches ValueError, app.py:1360-1385).

Expected: app.py 53.8% → ≥57%. Commit: "Cover app.py helper functions and view-button redirects".

### 5.2 `tests/test_save_dict_to_db5.py` — except-tails, material receiving, potato internals

New file. Reuse `chain` import and the wave-4 data dicts
(`tests/test_save_dict_to_db4.py`) as the payload suppliers.

- **Saver except-tails** (~25 three-line ranges): parametrized test: for each
  saver that has an uncovered `except ... raise` tail (datetime/temp-humi-dew/
  elog base savers at 151-238 and each workflow saver through 1570), monkeypatch
  `app_env.db.session.add` (or `db.session.commit`) to raise `RuntimeError` —
  monkeypatch on `sdb.db.session` instance patch restores after scope — call
  the saver with a minimal valid data dict and `pytest.raises(RuntimeError)`.
  Cheapest: one shared `boom` patch via `monkeypatch.setattr` applied in a
  helper, iterating savers list built as `(callable, minimal_dict)` pairs
  lifted from wave-4 tests. Note each saver needs `app_env.test_request_context()`
  if it calls flash-path helpers.
- **Material receiving** (1269-1477): parametrize `material_type` over
  ["Sensor", "FEH", "SEH", "VTRx", "Module Carrier", "Ground Balancer",
  "Jig", "Main Bridge", "Stump Bridge", "Kapton Strips", "Glue",
  "Bond Wire", "Wire Bonder Wedge Tool", "Unknown"] — build
  `form_data_dict = {"common_data": {...}, "material_type": t,
  "material_data": {"material_ids": [...], "expiry_dates": [...]}}` per the
  signature at 1268; "Glue"/"Bond Wire" need `expiry_dates` as
  `"2026-01-01"` strings; "Jig" ids are names; seed station via
  `factories.seed_parents` for `station_id`. Assert rows created for each
  concrete type and `Unknown` prints without rows. Also the two date
  ValueError branches (missing `date`, malformed date) at 1269-1283.
- **Potato internals** (1719-1866): `_parse_ts` with both formats and None;
  `refresh_lookup_tables` with `monkeypatch.setattr(sdb, "DATA_DIRS",
  [str(tmp_dir)])` containing two XML files named via the existing
  `make_potato_xml`/`potato_filename` helpers in
  `tests/test_admin_and_misc.py` (import them) — one grade-A, one grade-B
  (problem TYPE branch) → assert counts, and a truncated (unparsable) XML to
  hit the parse-error branch; `noise_test_diff_array`/`burnin_test_diff_array`
  with in-window/out-of-window timestamps and module-id matches; the
  `extract_data_from_file` grade!=A TYPE parsing (1813-1823) with a grade-B XML.
  Monkeypatch `get_burnin_test_data`/`get_noise_test` (sdb-level names) to
  return small dicts of the documented shape.

Expected: save_dict_to_db 73.9% → ≥90%. Commit: "Cover save_dict_to_db except-tails, material receiving, potato internals".

### 5.3 `tests/test_confirm_uploads2.py` — preview/confirm DCA upload routes (+ `seed_full_chain`)

First commit inside this sub-stage includes the new `seed_full_chain` helper in
`tests/factories.py` (body copied from postworld fixture; returns ids dict).

Routes: preview_sensor_iv 2581, preview_sensor_gluing 2693,
preview_needle_metrology 2795, preview_hybrid_gluing 2898, preview_pull_test
2993, confirm_sensor_gluing 2738, confirm_needle_metrology 2833,
confirm_hybrid_gluing 2936, confirm_pull_test 3026.

- Copy `install_fake`/`FakeProbeStation` pattern from
  `tests/test_confirm_uploads.py` (import or duplicate small stub classes;
  prefer importing the module's helpers where public, else copy — copying is
  fine and keeps files self-contained).
- Per route, BEFORE writing each test, read the handler body: note the
  format_py4db class imported lazily, the session pending key name (e.g.
  `pending_upload_sensor_gluing`), the entries it reads from that dict, and
  any on-disk file it opens (e.g. `preview_sensor_iv` opens
  `dca_dict["csvFile"]` — the stub must set that path to a real fixture CSV
  you create under `DATABASE/UPLOADS/...` in the tmp cwd).
- Seed rows: IVTable row via the existing raw-sqlite `iv_row` pattern;
  sensor-gluing/needle/hybrid/pull rows via `seed_full_chain` (full grids
  exist there) or raw sqlite where lighter — prefer chain rows, then
  `db.session.get` ids.
- For each confirm route: (a) POST with no pending session → 302; (b) POST
  with pending dict + 200-log → 302 and the row's `dca_upload_flag`/log field
  updated as the handler does (assert the exact field the handler writes);
  (c) failure log (`Response code: 500`) → handler-dependent outcome asserted
  from its body.
- For each preview route: GET with all path args (read the URL decorator for
  exact param order, e.g.
  `/preview_sensor_iv/<int:entry_id>/<date_time>/<sensor_name>/<temp>/<rh>`)
  → 200 with the stubbed module in place.

Expected: app.py → ≥60%. Commit: "Add seed_full_chain factory and cover preview/confirm DCA upload routes".

### 5.4 `tests/test_dca_state_routes.py` — status_update, mark_uploaded_*, detach/attribute/bulk

- **status_update** app.py:3707: with `seed_mr_row`-style rows — GET renders
  (200) with comment prefilled; POST valid (multipart with `status` from
  `STATUS_LIST \ {current}` + `comment` + optional file) → 302, `status`
  and `status_history` updated, file appended to `entry.files`; POST invalid
  category → flash + redirect; missing entry id → flash + redirect; POST
  where `save_elog_to_db` is monkeypatched (`app_module.save_elog_to_db`) to
  raise → assert the handler's exception branch (read body tail — rollback +
  flash or re-raise; assert current behavior).
- **mark_uploaded_burnin_module** (3286) / **mark_uploaded_burnin_all_modules**
  (3339) / **mark_uploaded_noise_test_gipht** (3084) / **ready_for_encapsulation**
  (3138): `test_workflow_routes3.py` covers the missing/error paths; add
  happy paths over seeded rows (burnin start row from wave-4 helper; noise
  row). Each handler lazily uploads to DCA — read body, stub the DCA boundary
  with the `sys.modules`/`app_module.<attr>` monkeypatch pattern as
  appropriate; assert 302 + flag/log-field writes exactly as coded.
- **detach_part_dca_upload** (3508) + **attribute_dca_upload** (3604): same
  treatment — seeded MaterialReceiving row + parts; happy path, invalid
  category (already covered), and any file-not-found branch in body.
- **Bulk_Detach** (3418): GET with seeded "unconsumed" SEH/ModuleCarrier rows
  (so `get_undetached_ids` returns rows) → 200 with parts listed; POST
  preview `"names": "SEH_X SEH_Y"` (names must equal the seeded `seh_id`s)
  → preview render; POST confirm `"confirm": "true", "ids": "<id1>,<id2>"`
  → redirect and the detach effect the handler performs (used=False on the
  referenced parents — assert per body).

Expected: app.py → ≥65%. Commit: "Cover DCA state-update and detach/attribute routes with seeded rows".

### 5.5 `tests/test_pipelines.py` — burnin stop route, enotes, cp_summary, three pipelines

- **burnin_test_stop** route (2450): seed a started BurninTestTable row via
  `sdb.save_burnin_test_start_data` (wave-4 helper) then GET
  `/burnin_test_stop/<primary_id>/<run_number>` (read decorator for exact URL)
  → 200; POST valid StopForm (`run` = str(run_number), `run_stop_date_time`,
  mandatory `burnin_box_root_file` file, `comment`) → 302 and the stop fields
  written (cycle_count, run_status). POST run mismatch → ValueError as coded
  (pytest.raises).
- **module_enotes** (870): GET with `?module_id=2S_18_5_NIS-11111` after
  `seed_full_chain` → 200 (cov: summary building); also ?module_id= missing.
- **cp_summary** (4518): after `seed_full_chain` → GET 200; assert response
  contains the seeded module id (CP groups derived from HybridGluing+Skeleton
  +VTRx; the fixture's vtrx id "VTRX1" yields no CP length — assert only 200,
  plus optionally a second VTRx named `vtrx_18_2` row to hit the parse branch;
  read `derive_module_type` at 3950 for the naming contract it needs).
- **skeleton_pipeline** (5048) and **sensor_pipeline** (4866): GET after
  seeding rows for every step they read (sensor_pipeline covers Kapton
  Gluing, HV Tail Bonding, HV Tail Encapsulation, HV isolation, IV, Sensor
  Gluing; skeleton_pipeline covers Skeleton Prep/Test chains) — seed rows
  with `seed_full_chain` + a KaptonGluing row (factories pattern in
  `tests/test_save_dict_to_db3.py::test_save_kapton_gluing_data`) + IV/HV
  rows via raw sqlite (`iv_row` pattern) → GET 200; then variants: a sensor
  with `used=True`/invalid rows to hit filter branches; one damaged-status
  row (`status="Damaged"`) if the pipeline reads it.
- **module_pipeline** (3862-4518, the largest): seed the complete chain
  (`seed_full_chain` + wire bonding + module encapsulation + module final
  + burnin rows — reuse POST payloads from `tests/test_add_data_post.py` via
  direct `sdb.save_*` calls, cheaper than HTTP) → GET `/module_pipeline` 200.
  Then targeted variants only per term-missing ranges remaining after the
  first run (dca flag on/false per table, missing intermediate steps to hit
  "gap" branches). Iterate: run coverage on app.py after each variant.

Expected: app.py → ≥70%. Commit: "Cover pipelines, module_enotes, cp_summary, burnin stop route".

### 5.6 `tests/test_visual_upload_and_sync.py` — visual-inspection API, sensor sync, create_batch

- **upload_visual_inspection_photo** (5515, 84 lines): seed an `IVCVQCTable`
  row (`sensor_label="S1"`, `batch_id`/`received_time`/vqc fields nullable —
  check model at database_tables.py:2302) via ORM; POST
  `/api/visual-inspection/upload` multipart `sensor_label` + `comments` +
  `images` file (extension must pass `_allowed_file` — read it) → 200 JSON
  success and updated row fields as the body codes (comment append,
  `sensor_visuals` path); then parametrize failures: missing label → 400,
  no files → 400, bad extension → 400, unknown label → 404, DB query raise
  (monkeypatch `IVCVQCTable.query` via `app_module` raise) → 500.
- **sync_local_database + _sync_one_sensor** (5318-5410): seed IVCVQCTable +
  a matching latest valid IVTable row with a real CSV on disk at the path
  the handler reads (`IV_UPLOAD_FOLDER` under tmp cwd — create fixture CSV
  with two `x,y` numeric rows) → invoke the route that calls it (find
  decorator just above 5318 or the `/sync` route referencing it; if none,
  call `app_module.sync_local_database()` directly in request context) →
  assert processed=1 and row's assembly fields written; error path: second
  sensor whose IVTable row points at a missing CSV → skipped=1 with reason,
  processed rows unaffected. `_read_xy`/`_load_normalized_csv`/
  `_extract_assembly_max`/`_row_to_sensor_dict` are exercised here too
  (keep 5.1's direct tests anyway).
- **create_batch** (5247): read body — it uploads batch data to DCA (likely
  `login_dca` or resthub import); stub at the boundary exactly where the
  body imports it; call direct in request context; assert the printed/returned
  summary.

Expected: app.py → ≥74%. Commit: "Cover visual inspection upload API and sensor DCA sync".

### 5.7 `tests/test_viewer_tools_seeded.py` — viewer_tools getters with seeded rows

For each getter in utilities/viewer_tools.py (list at 107-3368:
station, material_receiver, kapton_gluing, sensor_hv_tail_encapsulation,
sensor_hv_tail_pull_test, sensor_hv_isolation_tests, sensor_iv_tests,
sensor_gluing_data, needle_metrology, skeleton_tests, hybrid_gluing,
pull_test_data, wire_bonding_data, module_encapsulation_data,
module_encapsulation_glue_height_tests, noise_test, module_final_data,
burnin_test_data, module_comments, module_process_summary, elog_data,
module_additional_comment_data, sensor_hv_tail_bonding):

- Seed the matching workflow row(s) via `seed_full_chain` + raw-sqlite
  inserts where the ORM FK graph is heavy (pattern: fill every NOT NULL).
  For getters that only need the column list (e.g. `get_kapton_gluing_data`),
  use the wave-3 test seeder (`tests/test_save_dict_to_db3.py` has
  kapton/hv-tail/IV seeding tests to copy from).
- ALSO seed the row with `user_id`/`dca_upload_flag`/`dca_logfiles`/
  `status`/`status_history` populated — the getters build history strings,
  dca-log URLs and usernames through joined queries; a bare row skips
  exactly those branches.
- Call the getter inside `app_env.app.app_context()`; assert non-empty list
  and the key fields the return dict carries (read the getter's SELECT
  column list; assert one representative column per getter — don't assert
  entire rows).
- Helper region 354-507: `get_id_and_name_and_parent_history` with matched
  ids, `get_undetached_ids` with mixed used/unused rows,
  `get_id_from_name` hit-and-miss, `get_part_history_table` with rows whose
  `parent_history` / `status_history` contain multi-line, invalid-date, and
  None entries (each has its own parse branch).
- After the first pass, rerun term-missing on viewer_tools and add the
  stragglers it names (comment/dedupe/`compress_consecutive` variants,
  `_fmt` datetime edges) — do not guess the list up front.

Expected: viewer_tools 50.7% → ≥70%. Commit: "Exercise viewer_tools read models with seeded rows".

### 5.8 `tests/test_workflow_viewer_sweep.py` — workflow_viewer parameter sweeps

- Parametrize over every workflow branch in workflow_viewer.py (the list
  mirrors `workflow_model_map` names; read the route's if/elif chain first).
  For each: GET `/workflow_viewer?workflow_name=...` empty DB (covered) and
  seeded DB, asserting 200 and response containing one seeded business
  string (module_id / sensor_id / station name).
- Parameter combos per workflow (at least the heavier ones — material
  receiver, kapton gluing, sensor gluing, hybrid gluing, module final,
  burnin): `page=1, per_page=5`, `page=2, per_page=1`,
  `sort_by=<first sortable from the branch>, order=desc`, `order=asc`,
  `user=<seeded username>`, `id=<valid pk>`, `id=notanumber` (invalid-id
  branch recorded in tests as current behavior), combos of sort+page.
- Rows with `dca_logfiles="a.txt,b.txt"`, `status_history`,
  `parent_history` multi-line values → drives the URL-builder and
  history-formatting branches in both workflow_viewer and viewer_tools.
- After first pass, rerun term-missing on workflow_viewer and cover what it
  reports (likely `_render_paginated` URL building and per-branch else
  legs).

Expected: workflow_viewer 54.8% → ≥75%. Commit: "Sweep workflow_viewer parameters per branch".

### 5.9 Close-out (with the 5.8 commit or its own)

- Full coverage run; update the ledger table in `tests/AGENTS.md` with the
  new per-module standing; commit docs separately from code.
- Any genuinely unreachable remaining line (dead code per root AGENTS.md §12):
  `# pragma: no cover` + one-line comment citing §12 — production behavior is
  never modified to make tests pass.

### Stage 6 (still deferred; do NOT implement this run) — gate lock

Iterate term-missing to 100% across all modules, add `--cov-fail-under=100`
to `pyproject.toml` addopts, run green once, commit as gate-lock.

## Critical files & anchors

- `app.py:2450-3760 / 3707-3801` — burnin stop route; preview/confirm; status_update
- `app.py:3862-4518 / 4866-5177 / 5515-5660` — pipelines and visual upload API
- `utilities/viewer_tools.py:107-3368; 354-507` — read-model getters + history helpers
- `tests/test_confirm_uploads.py` / `tests/test_add_data_post.py::postworld` — stub + seeding patterns (factories.py gets `seed_full_chain`)
- `utilities/save_dict_to_db.py:1269-1866` — material receiving + potato internals

## Verification

After every sub-stage, from repo root (no pytest-xdist):

```bash
/opt/omp-venv/bin/python3 -m black tests/<changed files> && \
/opt/omp-venv/bin/python3 -m flake8 --extend-ignore=E501,W503,E203,E402 tests/<changed files> && \
/opt/omp-venv/bin/python3 -m pytest tests -q \
  --cov=app --cov=database_tables --cov=forms --cov=workflow_viewer \
  --cov=batch_sensor_qc --cov=routes --cov=utilities \
  --cov-branch --cov-report=term-missing --cov-report=json:/tmp/covN.json
```

- 0 failed AND the sub-stage's expected module coverage met (5.1 app≥57,
  5.2 save_dict_to_db≥90, 5.3 app≥60, 5.4 app≥65, 5.5 app≥70, 5.6 app≥74,
  5.7 viewer_tools≥70, 5.8 workflow_viewer≥75).
- New-behavior checks: each sub-stage asserts consumer-visible state — e.g.
  5.3 asserts `dca_upload_flag` and the log field the handler writes;
  5.4 asserts `status_history` prefix after status_update; 5.6 asserts the
  IVCVQCTable assembly fields after sync; 5.7 asserts a non-empty return
  list per getter.
- `git status` shows no tracked-file modifications from test runs (CWD
  isolation intact).

## Assumptions & contingencies

- Line numbers drift as NOTHING in production files changes in Stage 5; if a
  range differs, re-anchor by function name, not by number.
- If a handler's lazily-imported DCA/format_py4db boundary cannot be stubbed
  with the sys.modules pattern (imports `format_py4db` package `__init__`
  side effects), stub `sys.modules["format_py4db"]` itself with a bare
  module object plus the specific submodule entries.
- If `attribute_dca_upload`/`create_batch` turn out to require live resthub
  objects beyond one boundary, cover their pure pre-logic and pragma only the
  network call lines with a §12-style comment naming the blocker; tests win
  over pragmas wherever reachable.
- If an expected-coverage target is missed but tests pass, report the
  actual number, keep the commit, and let the 5.9 straggler pass absorb the
  delta — do not add speculative tests beyond the term-missing report.
- Branch `agent/extesive-test-coverage` is the commit target (already
  current); never rebase/amend; user-kept untracked files stay unstaged.
