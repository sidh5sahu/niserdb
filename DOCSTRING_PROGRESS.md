# DOCSTRING_PROGRESS

Google-style docstring campaign on `agent/docstring`. One commit per
documented object (model class + attributes = one commit). Docstring-only
changes: no behavior, signature, or formatting edits. Verified per commit
with `python -m py_compile` and docstring-only `git diff` review. The app
was never imported or run.

| module | objects | status | notes |
| --- | --- | --- | --- |
| `database_tables.py` | 48 classes | done (48 commits) | hub vs workflow vs V- inspection vs QC tables; columns with units/nullability/defaults, back_populates; module had no `__doc__`, none added |
| `utilities/password_utils.py` | 2 | done | module, password_checks |
| `utilities/add_user.py` | 2 | done | module, add_user (CLI `__main__`) |
| `utilities/reset_password.py` | 2 | done | module, reset_password |
| `utilities/primary_part_map.py` | 1 | done | dict constant module |
| `utilities/parentage_map.py` | 2 | done | module, ParentageMap; trivial accessors skipped as obvious |
| `utilities/calculate_dew_point.py` | 2 | done | existing calculate_dew_point docstring extended, original kept |
| `utilities/nextcrontime.py` | 4 | done | module, parse_field, next_run_time, get_crontime_from_config |
| `utilities/save_files.py` | 4 | done | module + 3 savers; known unreachable duplicate except recorded in questions |
| `utilities/dca_upload.py` | 2 | done | module, is_success ("Response code: 200" marker) |
| `utilities/list_service.py` | 12 | done | build_filters/fetch_tuples full semantics; abortable `ValueError(Ellipsis)` recorded |
| `utilities/save_dict_to_db.py` | 46 | done | module (comment block) + 45 functions; transaction boundaries and lineage documented; 3 factually wrong existing docstrings rewritten |
| `utilities/create_dict_using_forms.py` | 39 | done | 38 new + material_receiver_form_dict kept; needle-metrology double-save documented |
| `batch_sensor_qc.py` | 13 | done | 3 new + 10 existing kept; rhapi.py untouched, mocked at login_dca boundary |
| `utilities/viewer_tools.py` | 64 | done | module + 23 new; 40 existing kept as accurate |
| `workflow_viewer.py` | 8 | done | module + 7; 4 obvious inner one-liners skipped |
| `routes/resources_endpoints.py` | 15 | done | blueprint (no URL prefix, `/login_required`, file serving), serve_resource + 13 wrappers |
| `forms.py` | 37 classes + module | done | 38 commits, 421 insertions / 0 deletions; 3 dead classes noted |
| `app.py` | module + ~66 | done | module + 65 helpers/routes documented; 11 skipped with accurate existing docstrings; `__main__` glue undocumented |

## Skipped by design

- `rhapi.py`, `format_py4db/` (incl. `tools/` symlink), `static/jsroot`,
  `migrations/`, `templates/`, `tests/` — vendored, upstream, or excluded
  per AGENTS.md.
- `scripts/*.sh`, `services/*` — shell/config already covered by their
  READMEs; not Python.
- Trivial dunders and obvious private one-liner helpers per the campaign
  content rules; all skips are named in the per-module progress entries
  below.

## Open questions

Recorded in `DOCSTRING_QUESTIONS.md` (25+ items): duplicate model-column
declarations, suspected duplicate saves, unpack-None crashes, cron
convention, dead form classes, and process notes on two git race repairs
(both verified content-preserving).

## Per-module detailed logs (source: agent scratch files)

<details><summary>app.py object list</summary>

module, _allowed_file, load_user, inject_port, utility_processor,
attach_user, log_request, logger_add, home, login, logout, nologin,
secrets, work_flow, workflow_viewer_route, material_receiver_category_route,
jsroot, download_file, get_image, sensor_summary_viewer,
get_sensor_summary_api, module_summary_viewer, api_module_summary,
module_enotes, show_database_table, query_db, download, process_data,
stations, show_form, CLI_HV_form, CLI_IV_form, CLI_Skeleton_test_form,
CLI_Noise_test_form, CLI_needle_metrology_form, add_data, burnin_test_stop,
visual_inspection_data, edit_entry, preview_sensor_iv, parent_history,
confirm_sensor_iv_upload, preview_sensor_gluing,
confirm_sensor_gluing_upload, preview_needle_metrology,
confirm_needle_metrology_upload, preview_hybrid_gluing,
confirm_hybrid_gluing_upload, preview_pull_test, confirm_pull_test_upload,
mark_uploaded_noise_test_gipht, ready_for_encapsulation,
upload_module_encapsulation_glue_height_test, invalidate_entry,
disassemble_entry, mark_uploaded_burnin_module,
mark_uploaded_burnin_all_modules, Bulk_Detach, detach_part_dca_upload,
detach_part, attribute_dca_upload, status_update, toggle_used, _fmt_date,
_fmt_date_no_year, module_pipeline, cp_summary, inventory, secret,
sensor_pipeline, skeleton_pipeline, get_port, _row_to_sensor_dict,
sensor_qc_dashboard, sensor_qc_file, create_batch,
upload_visual_inspection_photo, potato_viewer, run_potato_import,
full_reset_potato_table — documented.
Skipped (accurate existing docstrings kept): get_next_page, fetch_local_db,
sync_local_database, _sync_one_sensor, _bare_path, _extract_assembly_max,
_load_normalized_csv, _read_xy, _plot_combined, _read_reset_lock_info,
_write_reset_lock_info.

</details>
