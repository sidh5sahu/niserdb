# Architecture

The NISER Tracker Local Database is a Flask + SQLAlchemy application backed
by a single SQLite file, `DATABASE/DB/nisers.db`, that manages parts,
assembly workflow steps, and quality-control data for the CMS Outer Tracker
module assembly. There is no application factory: `app.py` builds the `app`,
`db`, and extensions at module level on import. The same SQLite file is read
through two different access layers — the ORM for writes and most views,
and raw `sqlite3` for the workflow viewer — described in
[Read paths](#read-paths-two-database-layers).

This page is the cross-cutting view: the registry tables that drive every
generic route, the parts-to-assembly lineage model, the write path, the DCA
upload pipelines, potato import concurrency, and deployment. Per-symbol API
details live in the [Reference](#where-to-go-next) pages.

## Registry tables drive everything

Most routes are generic: they receive a table or workflow *name* as a URL
argument and dispatch on module-level lookup tables. These registries are
the spinal cord of the application — their combined behavior is what no
individual docstring shows.

| Registry | Defined at | Drives |
| --- | --- | --- |
| `workflow_model_map` | `app.py:289` | Workflow display name → workflow model. Resolves the `workflow_name` URL argument in `edit_entry`, `invalidate_entry`, the status-display/toggle-status routes, and the workflow viewer. |
| `STATUS_LIST` | `app.py:361` | The status vocabulary: `["", "Good", "Bad", "Damaged", "Needs retest", "Needs repair", "Untested", "Under test", "Not Usable"]`. The status-change route offers `set(STATUS_LIST) - {current_status}`. |
| `TABLES` | `app.py:313` | Class-name string → model class. Used where routes receive the raw table name. |
| `FORM_MAPPING_VISUAL_INSPECTION` | `app.py:374` | Material type → `[form class, id column, part model, V-table model]`, e.g. `"sensor_visual": [SensorVisualForm, "sensor_id", SensorTable, VSensorTable]`. |
| `parentage_map` | `utilities/parentage_map.py` | Bidirectional parent-table ↔ child-table ↔ FK-columns registry, consumed by both lineage propagators (below). |
| `primary_part_map` | `utilities/primary_part_map.py` | Table name → human part-id column (e.g. `"SensorGluingTable": "module_id"`), used to name parts in lineage strings. |

`parentage_map` is the structural registry. Its `add(parent, child_type,
column)` calls record every part-of edge in the assembly:

- `SensorGluingTable → SensorTable` via `top_sensor_id` / `bottom_sensor_id`
- `SensorGluingTable → MainBridgeTable` via `main_bridge_R_id` / `main_bridge_L_id`
- `SensorGluingTable → StumpBridgeTable` via `stump_bridge_seh_id` / `stump_bridge_gb_id`
- `SensorGluingTable → ModuleCarrierTable` via `module_carrier_id`
- `SkeletonTable → FEHTable` via `feh_R_id` / `feh_L_id`
- `SkeletonTable → SEHTable` via `seh_id`, `→ VTRxTable` via `vtrx_id`,
  `→ GroundBalancerTable` via `ground_balancer_id`
- `HybridGluingTable → SensorGluingTable` via `sensor_gluing_id`, and
  `HybridGluingTable → SkeletonTable` via `skeleton_id`

Both directions are stored (`parent_to_children` and `child_to_parents`), so
callers can walk down from a workflow row to its parts or up from a part to
its workflows.

The combined pattern: **adding a workflow = one model + one form + an entry
in `workflow_model_map` + `parentage_map` links.** Add those, and every
generic route — add/edit/invalidate/status toggle, file upload, the viewer —
works against the new step without further per-step code.

## The three-row write pattern

Every `save_*_data_to_db` function in `utilities/save_dict_to_db.py` is
self-committing (callers never call `db.session.commit()` themselves), and
a successful add-data POST writes up to four kinds of rows:

1. **The workflow-table row** itself (one per step result).
2. A **`DateTimeTable`** row via `save_datetime_to_db`
   (`utilities/save_dict_to_db.py:265`) recording when the work was done;
   the workflow row stores its id.
3. A **`TempHumiDewTable`** environmental row via
   `save_temp_humi_dew_to_db` (`utilities/save_dict_to_db.py:312`), with
   the dew point computed by `calculate_dew_point`
   (`utilities/calculate_dew_point.py:7`).
4. An **`ElogTable`** audit row via `save_elog_to_db`
   (`utilities/save_dict_to_db.py:349`) recording user, action, table, and
   row id.

File uploads follow the same pattern: paths land on the row as
comma-separated strings, handled by `utilities/save_files.py`.

## Parts, workflow rows, and lineage

The domain model has two row families:

- **Part rows** (inventory hubs): `SensorTable`, `FEHTable`, `SEHTable`,
  `KaptonStripsTable`, `GlueTable`, `MainBridgeTable`, `StumpBridgeTable`,
  `ModuleCarrierTable`, `VTRxTable`, `GroundBalancerTable`, etc. Identified
  by business strings (`sensor_id`, `kapton_id`), but these are *not* primary
  keys — part rows have integer PKs.
- **Workflow rows** (assembly/QC steps): `SensorGluingTable`,
  `SkeletonTable`, `HybridGluingTable`, `IVTable`, `PullTestTable`, ... —
  each references part PKs via integer FK columns, exactly the columns
  registered in `parentage_map`.

Two flags carry lifecycle semantics:

- **Soft delete**: `valid=False` invalidates a row (an elog entry is
  written); the row is never deleted.
- **Consumption**: `used=True` marks a part consumed downstream, so it no
  longer appears in "available" pick lists.

The `VSensorTable` / `VFEHTable` / ... visual-inspection tables are
independent duplicate rows, *not* database views — `FORM_MAPPING_VISUAL_INSPECTION`
routes each inspection to both the part model and the V-table model.

### Lineage propagators

`parentage_map` is consumed by two propagators in
`utilities/save_dict_to_db.py`:

- `propagate_parent_lineage` (`utilities/save_dict_to_db.py:589`) — called
  after a workflow row commits, and from the
  detach/invalidate/disassemble routes. Walks the parent's link columns
  via `parentage_map`; for every linked valid child part it flips `used`
  (True on `Attach` — except stump-bridge children, deliberately left
  as-is — False on `Detach`/`Invalidate`/`Disassemble`), resets the child's
  `detach_dca_upload_flag` to False on `Attach` when the column exists, and
  appends a line to the child's `parent_history` in the format
  `"<Action> in <ParentTable|id> <part_name> at <timestamp>"`.
- `propagate_child_heritage` (`utilities/save_dict_to_db.py:396`) — used by
  the attach/detach part routes. Walks the inverse direction, from a child
  part up to every valid referencing parent *and* each parent's
  grandparents. Appends to the parent's `comment` and the child's
  `parent_history`, rewrites the parent's link column (child id on
  `Attach`, `None` on `Detach`), and skips parents whose `status` is
  `"Disassemble"`.

Actions recognized by both: `Attach`, `Detach`, `Invalidate`, `Disassemble`.

**Design note:** lineage is a text ledger — newline-separated entries in
`comment` / `parent_history` — not a join table. The viewer reparses it:
`strip_invalidated_lines` (`utilities/viewer_tools.py:343`),
`parse_history_entries` (`utilities/viewer_tools.py:373`), and
`compress_consecutive` (`utilities/viewer_tools.py:410`) strip
Invalidate/Attach cancellation pairs and condense repeated entries for
display.

### The add-data flow

```mermaid
flowchart LR
    A[Part selection page\nvalid and unused parts] --> B[Form POST]
    B --> C[create_dict_using_forms getter]
    C --> D[save_*_data_to_db\nrow + DateTime + TempHumiDew + Elog]
    D --> E[propagate_parent_lineage\nused flags + parent_history]
    E --> F[Redirect to workflow viewer]
```

## Read paths: two database layers

The same SQLite file is read through two stacks:

- **ORM (Flask-SQLAlchemy)** — used for all writes and most list views.
  Query helpers live in `utilities/list_service.py`:
  `fetch_tuples` (`utilities/list_service.py:169`),
  `fetch_array` (`utilities/list_service.py:239`), and
  `fetch_available_ids` (`utilities/list_service.py:276`), with a
  `field__op` filter mini-language built by `build_filters`
  (`utilities/list_service.py:101`).
- **Raw `sqlite3`** — used by all workflow viewer pages.
  `workflow_viewer.query_db` (`workflow_viewer.py:294`) runs read-only
  SELECTs against `DB_PATH = "DATABASE/DB/nisers.db"`
  (`workflow_viewer.py:54`); the `viewer_tools.get_*` fetchers build the
  free-form joins and pagination that the viewer needs.

The raw layer exists because the viewer predates the ORM era and needs
arbitrary joins plus pagination that were awkward to express then. The
practical consequence: `DB_PATH` is CWD-relative, so both the
SQLAlchemy URI and the raw-SQLite path must be repointed in tests (see
[Testing model](#testing-model)).

## CERN DCA integration

Two independent flows push and pull data from the CERN DCA (condition and
production database for the CMS Tracker).

### Per-test upload (preview, then confirm)

Every "show upload" viewer route stages its payload in the session under
keys like `session["pending_upload_sensor_iv"]`,
`pending_upload_sensor_gluing`, `pending_upload_needle_metrology`,
`pending_upload_hybrid_gluing`, `pending_upload_pull_test`, then renders a
confirmation template. The matching `confirm_*_upload` POST route —
`confirm_iv_test_upload`, `confirm_sensor_gluing_upload`
(`app.py:3148`), `confirm_needle_metrology_upload` (`app.py:3271`),
`confirm_hybrid_gluing_upload` (`app.py:3398`), `confirm_pull_test_upload`
(`app.py:3517`) — pops the payload, lazily imports the right
`format_py4db.<Formatter>` module, runs it with `upload=True`, and checks
`utilities/dca_upload.is_success(logFile)`, whose success marker is the
literal string `"Response code: 200"` in the upload log
(`utilities/dca_upload.py:5`). On success (or failure) it writes an elog
entry, sets the row's `dca_upload_flag=True` via `update_record`, and
appends the log filename to the row's `dca_logfiles`.

`format_py4db/` is an opaque git submodule (CERN's upload-formatting code);
treat it as an external API and do not extend it.

### Batch sensor QC

`batch_sensor_qc.py` implements a bulk read pipeline:

1. `/create_batch` POST → `login_dca()` (`batch_sensor_qc.py:117`), which
   constructs an authenticated `RhApi` against
   `RHAPI_URL = "https://cmsdca.cern.ch/trk_rhapi"` with SSO credentials
   from `credential_dca.txt`.
2. `process_batch` looks up all sensors in the batch from `p1120`
   (NAME_LABEL, RECORD_LASTUPDATE_USER), then bulk-fetches IV
   (VOLTS/CURRNT_NAMP from `c1700`), CV (VOLTS/CAPCTNC_PFRD from `c1720`),
   and depletion voltage (DEPLETION_VLTG_V from `c3960`) for the whole batch
   — six total DB round trips per batch.
3. Per-sensor splits are done with pandas; CSVs and mplhep-styled plots are
   written to the output folder.
4. Import `app` exactly once per test process — no `pytest-xdist` (shared
   module globals and CWD make parallel testing unsafe).

`rhapi.py` is borrowed, opaque RestHub/SSO client code — mock `RhApi` at
the `batch_sensor_qc` boundary in tests; do not refactor it.

## Potato (grader XML) import pipeline

"Potato" data are grader XML files dropped onto the `/potatodata` tree;
`import_potato_data` rewrites `PotatoTable` from them.

- **Lookup tables are process-lifetime mutable module state**
  (`utilities/save_dict_to_db.py:2366-2369`): `parsed_data`,
  `PARSED_LOOKUP`, `NOISE_LOOKUP`, `BURNIN_LOOKUP`. They are rebuilt by
  `refresh_lookup_tables` (`utilities/save_dict_to_db.py:2490`) from
  `DATA_DIRS = ["/potatodata/Grader", "/potatodata/NotUploading/Grader"]`
  (`utilities/save_dict_to_db.py:2353`) and never persisted.
- **One directory scan and one name parse per run**: `_potato_xml_files`
  (`utilities/save_dict_to_db.py:2472`) globs `DATA_DIRS` once, name-sorted
  within each directory. `import_potato_data` parses each file name once
  (`extract_data_from_file_name`) and hands both the path list and those
  rows to `refresh_lookup_tables(files=..., filename_rows=...)`, which only
  scans `DATA_DIRS` and parses names when called without them; the rows
  become `parsed_data`, so callers must not mutate them
  (`extract_data_from_file` copies the row it is given).
- **Matching** is by module name parsed from the XML *filename* plus a time
  window: noise results match a `NoiseTestGiphtTable` row within ±300 s;
  burnin results match within the run's start–stop span.
- **One duplicate snapshot, chunked inserts**: a single projection of
  `POTATO_KEY_COLUMNS` (`utilities/save_dict_to_db.py:2722`) replaces the
  per-file `filter_by` probe, and new rows are written in
  `POTATO_IMPORT_CHUNK_SIZE`-row `executemany` chunks
  (`utilities/save_dict_to_db.py:2717`, `_insert_potato_rows`) with one
  commit per chunk — a committed row costs a journal fsync, a batched row
  does not. A failed chunk rolls back and moves its files to
  `failed_files`. Parsing stays serial: `xml.etree` holds the GIL, so a
  thread pool measured slower than the plain loop and was dropped.
- **Parse cache**: only `problem_type` and `run_type` come from the XML
  body, so only those are cached, per absolute path, in
  `/tmp/potato-parse-cache-<UID>.json` (`POTATO_PARSE_CACHE_PATH`,
  `_read_potato_parse_cache`, `_write_potato_parse_cache`). The file is read
  once per Flask process (`_get_potato_parse_cache`) and kept in memory
  (`_store_potato_parse_cache`), so repeat imports skip the JSON load; a
  restart reloads it. Every run rebuilds the map from the files it actually
  scanned and rewrites the cache only when the map changed, so deleted or
  moved files drop out on their own. Name-derived columns and
  `dca_upload_flag`
  (`_potato_dca_upload_flag`) are recomputed each run: a companion `.root`
  can appear later under an unchanged XML path. `?force=1` on
  `/full_reset_potato_table` (the `-f` button beside Full Reset) bypasses
  the cache and parses every file again; `/run_potato_import` always uses
  it.
- **Cross-worker serialization**: `import_potato_data` takes a
  non-blocking `fcntl.flock` on
  `/tmp/import-potato-lock-<UID>.json` (`utilities/save_dict_to_db.py:2810`);
  the current holder is recorded as JSON `{user, start_time}` so
  a second WSGI worker can report who holds it. `full_reset_potato_table`
  uses the same pattern on `/tmp/reset-potato-lock-<UID>.json`
  (`app.py:6863`).
- **Trigger**: the noise-test GIPHT workflow route starts
  `import_potato_data` in a background daemon thread
  (`Thread(target=import_potato_data, daemon=True).start()`, `app.py:2643`).

## Runtime and deployment

- **No app factory.** Importing `app.py` has side effects: it creates
  `DATABASE/UPLOADS`, generates `.secret_key` if missing, opens
  `logs/app.log`, and registers the `endpoints_bp` blueprint from
  `routes/resources_endpoints` (`app.py:419`).
- **Service**: runs as a user systemd unit, `flask-app.service`
  (`systemctl --user restart flask-app.service`).
- **Cron restarts twice daily** per `services/cron_time.conf`; the restart
  also wipes `.secret_key`, forcing re-login per half-day period.
- **DB sync**: `scripts/sync_DATABASE.sh --delete` rsyncs `DATABASE/` from
  the NISER backup server and rolls `nisers_backup.db` over `nisers.db`.
- **Migrations**: Alembic under `migrations/` (~16 versions) — never edit
  history manually; `flask db upgrade` is part of the update procedure.
- **Environment**: `setup.sh` exports the `/potatodata`-tree variables
  (`POTATODIR`, `TEST_OUTPUT_FILES_DIR`, `ANALYZER_FILES_DIR`, ...).
- **Paths are CWD-relative**: most upload and DB paths resolve against
  `os.getcwd()`, so the service must run from the repo root.

## Testing model

Tests isolate a throwaway SQLite file per test rather than the real DB.
The canonical harness (`tests/conftest.py`):

1. `monkeypatch.chdir(tmp_path)` and recreate the expected directory
   structure (`DATABASE/DB`, `DATABASE/UPLOADS`, a `services` symlink).
2. Replace the Flask-SQLAlchemy engine after import:
   dispose `db.engines[None]` and install a fresh `create_engine(uri)`.
3. Repoint the raw layer: set `app_module.db_dir` (used by `query_db`).
4. Mock `RhApi` at the `batch_sensor_qc` boundary; stub lazily imported
   `format_py4db` modules via `sys.modules` patching.
5. Import `app` exactly once per test process — no `pytest-xdist` (shared
   module globals and CWD make parallel testing unsafe).

Coverage gate: **100%** for `app`, `database_tables`, `forms`,
`workflow_viewer`, `batch_sensor_qc`, `routes`, and `utilities` (excluding
`rhapi.py`, `format_py4db/`, `migrations/`) — see `AGENTS.md` §11.2 for the
exact `pytest --cov` command. Route tests follow a minimum matrix:
GET anonymous, GET authenticated (empty + seeded DB), POST success, POST
failure with no DB side effects.

## Where to go next

- API reference: [database models](reference/database_tables.md),
  [application routes](reference/app.md),
  [workflow viewer](reference/workflow_viewer.md),
  [DCA batch sensor QC](reference/batch_sensor_qc.md),
  [forms](reference/forms.md), and the
  [utilities](reference/utilities/list_service.md) pages.
- Test suite docs: [conftest](reference/test/conftest.md) and the rest of
  `reference/test/`.
- `AGENTS.md` in the repository root — project conventions, commands, and
  the testing contract in full.
- `README.md` and `DEVELOPERS.md` in the repository root — user and
  developer guides.
