# Persistence and lineage core of the tracker application.

# Every ``save_*_to_db`` function here turns a request/form dict into ORM rows
# (a workflow-table row plus companion DateTimeTable, TempHumiDewTable and
# ElogTable rows) and commits them itself; callers do NOT commit. Lineage is
# maintained by :func:`propagate_parent_lineage` (used-flag and parent_history
# propagation from a workflow row down to its child parts) and
# :func:`propagate_child_heritage` (comment/parent_history propagation from a
# part upwards to its parents and grandparents). The module also implements the
# PotatoTable import pipeline: parsed grader XML files under ``/potatodata`` are
# matched against NoiseTestGiphtTable and BurninTestTable rows through the
# module-level mutable lookups ``parsed_data``/``PARSED_LOOKUP``/
# ``NOISE_LOOKUP``/``BURNIN_LOOKUP`` (rebuilt by
# :func:`refresh_lookup_tables`; process-lifetime scoped, never persisted), and
# the import itself is serialised across WSGI worker processes with an
# ``fcntl.flock``-guarded lock file in ``/tmp``.
import os
import time
import json
import fcntl
import datetime
from pathlib import Path
import xml.etree.ElementTree as ET
import math
import pandas as pd
from typing import Optional
from flask_login import current_user
from flask import flash
from database_tables import (
    db,
    UserTable,
    ElogTable,
    DateTimeTable,
    StationTable,
    TempHumiDewTable,
    MaterialReceivingCommonTable,
    SensorTable,
    FEHTable,
    SEHTable,
    MainBridgeTable,
    StumpBridgeTable,
    KaptonStripsTable,
    VTRxTable,
    GroundBalancerTable,
    GlueTable,
    BondWireTable,
    WireBonderWedgeToolTable,
    ModuleCarrierTable,
    JigTable,
    VSensorTable,
    VFEHTable,
    VSEHTable,
    VMainBridgeTable,
    VStumpBridgeTable,
    KaptonGluingTable,
    SensorHVTailBondingTable,
    SensorHVTailEncapsulationTable,
    HVTable,
    IVTable,
    SensorGluingTable,
    NeedleMetrologyTable,
    SkeletonTable,
    SkeletonTestTable,
    SensorHVTailPullTestTable,
    HybridGluingTable,
    ModuleEncapsulationTable,
    ModuleEncapsulationGlueHeightTestTable,
    PullTestTable,
    WireBondingTable,
    NoiseTestGiphtTable,
    ModuleFinalTable,
    ModuleAdditionalCommentTable,
    BurninTestTable,
    PotatoTable,
    IVCVQCTable,
)
import database_tables as dbt

def _resolve_model(name):
    """Resolve a model name string to its class from database_tables."""
    try:
        return getattr(dbt, name)
    except AttributeError:
        raise ValueError(f"Model name '{name}' not found in database_tables.")

from utilities.calculate_dew_point import calculate_dew_point
from utilities.parentage_map import parentage_map
from utilities.primary_part_map import primary_part_map
from utilities.list_service import fetch_array
from utilities.viewer_tools import get_noise_test, get_burnin_test_data


def get_current_user_id():
    """Return the id of the logged-in user, or None when anonymous.

    Reads Flask-Login's ``current_user`` proxy, so a request (or app)
    context must be active.

    Returns:
        int: ``UserTable.id`` of the authenticated user.
        None: when no user is authenticated.
    """
    if current_user.is_authenticated:
        return current_user.id
    else:
        return None  # Or raise an exception if preferred


def get_current_username():
    """Return the username of the logged-in user, or None when anonymous.

    Reads Flask-Login's ``current_user`` proxy, so a request (or app)
    context must be active. Used by the PotatoTable import to record who
    triggered the run in the lock file.

    Returns:
        str: ``UserTable.username`` of the authenticated user.
        None: when no user is authenticated.
    """
    if current_user.is_authenticated:
        return current_user.username
    else:
        return None

def save_batch_results_to_db(result):
    """
    Persist the output of one DCA batch sensor-QC run into IVCVQCTable.

    Input is the dict returned by ``batch_sensor_qc.process_batch()``, keyed
    by a single batch id mapping to a list of per-sensor record dicts. For
    each record the sensor is resolved by its string label against
    ``SensorTable.sensor_id``; records with no label or an unknown label are
    skipped (and reported as such). A matching IVCVQCTable row (same
    ``batch_id`` and sensor FK) is updated in place, otherwise a new row is
    inserted. Assembly IV columns, comments, statuses and validity are never
    touched here. The id of the currently logged-in user (or None) from
    :func:`get_current_user_id` is stamped on every row. This function
    commits the transaction itself (rollback-and-raise on failure).

    Args:
        result: mapping ``{batch_id: [record, ...]}``; each record carries
            CSV/plot paths, VQC/SQC max voltage/current, depletion voltage
            and received time for one sensor.

    Returns:
        dict: ``{"batch_id", "inserted", "updated", "skipped"}`` where
        ``skipped`` lists sensor labels whose records were not saved. For a
        falsy input the counts are zero and ``batch_id`` is None.

    Raises:
        Exception: re-raised after ``db.session.rollback()`` if the final
            commit fails.
    """
    user_id = get_current_user_id()
    if not result:
        return {"batch_id": None, "inserted": 0, "updated": 0, "skipped": []}

    batch_id = next(iter(result.keys()))
    records = result[batch_id]

    inserted = 0
    updated = 0
    skipped = []

    for rec in records:
        sensor_label = rec.get("sensor_id")
        if not sensor_label:
            print("[WARNING] Record with no sensor_id in result — skipping.")
            continue

        # SensorTable.sensor_id is the string label column (per confirmed schema),
        # distinct from IVCVQCTable.sensor_id (the int FK to SensorTable.id).
        sensor_row = SensorTable.query.filter_by(sensor_id=sensor_label).first()
        if sensor_row is None:
            print(f"[WARNING] No SensorTable row found for sensor_id='{sensor_label}' — skipping.")
            skipped.append(sensor_label)
            continue

        # Only the fields process_batch() actually produces — never touch
        # assembly_iv_csv / assembly_I_max / assembly_V_max / sensor_visuals /
        # comment / status / status_history / valid here.
        field_values = dict(
            batch_id=batch_id,
            sensor_label=sensor_label,
            received_time=rec.get("received_time"),
            vqc_csv_path=rec.get("vqc_csv_path"),
            sqc_csv_path=rec.get("sqc_csv_path"),
            iv_plot_path=rec.get("iv_plot_path"),
            VQC_MAX_VOL=rec.get("VQC_MAX_VOL"),
            VQC_MAX_CURRENT=rec.get("VQC_MAX_CURRENT"),
            SQC_MAX_VOL=rec.get("SQC_MAX_VOL"),
            SQC_MAX_CURRENT=rec.get("SQC_MAX_CURRENT"),
            vqc_cv_path=rec.get("vqc_cv_path"),
            sqc_cv_path=rec.get("sqc_cv_path"),
            cv_plots_path=rec.get("cv_plots_path"),
            Depletion_voltage=rec.get("Depletion_voltage"),
            user_id=user_id,
            sensor_id=sensor_row.id,
        )

        existing = IVCVQCTable.query.filter_by(
            batch_id=batch_id, sensor_id=sensor_row.id
        ).first()

        if existing:
            for key, value in field_values.items():
                setattr(existing, key, value)
            updated += 1
        else:
            db.session.add(IVCVQCTable(**field_values))
            inserted += 1

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    print(f"[INFO] Batch {batch_id}: inserted {inserted}, updated {updated}, "
          f"skipped {len(skipped)} ({skipped})")

    return {"batch_id": batch_id, "inserted": inserted, "updated": updated, "skipped": skipped}


def update_record(model, primary_id, field_name, new_value):
    """Update a single column of one existing row and commit.

    Loads the row by primary key with ``db.session.get`` (no ``valid``
    filtering: invalidated rows can still be updated), assigns the new
    value, and commits. Callers such as ``save_kapton_gluing_data`` use this
    for small follow-up updates after their own commit.

    Args:
        model: SQLAlchemy model class of the row.
        primary_id: primary-key value of the row to update.
        field_name: name of the column (model attribute) to set.
        new_value: replacement value, stored as-is (no coercion).

    Returns:
        The updated model instance, or None when no row with that
        primary key exists (nothing is written in that case).

    Raises:
        AttributeError: when the model has no attribute ``field_name``.
        Exception: re-raised after ``db.session.rollback()`` on any
            commit failure.
    """
    try:
        record = db.session.get(model, primary_id)
        if not record:
            return None
        if not hasattr(record, field_name):
            raise AttributeError(
                f"Field '{field_name}' does not exist in {model.__tablename__}"
            )

        setattr(record, field_name, new_value)
        db.session.commit()
        return record
    except Exception as e:
        db.session.rollback()
        raise e


def save_datetime_to_db(working_datetime):
    """Insert one DateTimeTable row for a workflow timestamp and commit.

    Called at the start of nearly every ``save_*`` function; the returned
    id is stored as the ``date_time_id`` foreign key of the workflow row.
    A string is parsed strictly as ``YYYY-MM-DDTHH:MM``; other formats
    raise ValueError. Commits inside, so when a later part of the
    surrounding save function fails, this row stays in the DB (there is
    no cleanup of already-committed companion rows).

    Args:
        working_datetime: workflow timestamp as a ``YYYY-MM-DDTHH:MM``
            string or a ``datetime.datetime`` object. Must be truthy.

    Returns:
        int: id of the inserted DateTimeTable row.

    Raises:
        ValueError: when ``working_datetime`` is falsy or the string is
            not in the expected format.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    working_datetime_value = working_datetime
    if not working_datetime_value:
        raise ValueError("The 'working_datetime' field is required.")
    try:
        if isinstance(working_datetime_value, str):
            working_datetime_value = datetime.datetime.strptime(
                working_datetime_value, "%Y-%m-%dT%H:%M"
            )
    except ValueError:
        raise ValueError(
            f"The 'working_datetime' must be in 'YYYY-MM-DD HH:MM' format. Current value: {working_datetime_value}"
        )
    new_record = DateTimeTable(working_datetime=working_datetime_value)
    try:
        db.session.add(new_record)
        db.session.flush()
        new_record_id = new_record.id
        db.session.commit()
        return new_record_id
    except Exception as e:
        db.session.rollback()
        raise e


def save_temp_humi_dew_to_db(temp_humi_dew_data: dict):
    """Insert one TempHumiDewTable environmental-reading row and commit.

    Keys not matching a TempHumiDewTable column are silently dropped, so
    callers can pass extra keys. Callers typically pass ``temperature`` and
    ``humidity`` plus ``dew_point`` (computed via
    ``utilities.calculate_dew_point``); missing values default to 0.0
    (workflow saves) or -999 (module encapsulation, noise GIPHT and
    material receiving) at the call sites, indicating "not recorded".
    Commits inside; on failure rolls back and re-raises.

    Args:
        temp_humi_dew_data: mapping of TempHumiDewTable column names to
            values; unknown keys are ignored.

    Returns:
        int: id of the inserted row, stored as ``temp_humi_dew_id`` on
        the calling workflow row.

    Raises:
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    valid_fields = {column.name for column in TempHumiDewTable.__table__.columns}
    filtered_data = {k: v for k, v in temp_humi_dew_data.items() if k in valid_fields}

    temp_humi_dew_record = TempHumiDewTable(**filtered_data)

    try:
        db.session.add(temp_humi_dew_record)
        db.session.commit()
        return temp_humi_dew_record.id
    except Exception as e:
        db.session.rollback()
        raise e


def save_elog_to_db(
    date_time_id, user_id, action, table_name, table_rows, remarks_material_receiver=""
):
    """Append one ElogTable audit entry and commit.

    Called by almost every ``save_*`` function right after its workflow row
    is committed, recording who did what to which table. Note
    ``table_rows`` holds a single integer row id despite its plural name.
    This function commits inside; if it fails, the already-committed
    workflow row stays saved while the elog entry is lost (rollback +
    re-raise).

    Args:
        date_time_id: DateTimeTable id for the action timestamp.
        user_id: UserTable id of the actor (None for anonymous imports).
        action: short action verb, e.g. ``"added"``, ``"Attach"`` or the
            burn-in ``run_status`` string.
        table_name: ``__tablename__`` of the affected table.
        table_rows: integer PK of the affected row in ``table_name``.
        remarks_material_receiver: extra remark used only by material
            receiving (e.g. ``"15 Sensor 12 - 26"``); defaults to "".

    Returns:
        int: id of the inserted ElogTable row.

    Raises:
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    elog_record = ElogTable(
        date_time_id=date_time_id,
        user_id=user_id,
        action=action,
        table_name=table_name,
        table_rows=table_rows,
        remarks_material_receiver=remarks_material_receiver,
    )
    try:
        db.session.add(elog_record)
        db.session.flush()
        elog_record_id = elog_record.id
        db.session.commit()
        return elog_record_id
    except Exception as e:
        db.session.rollback()
        raise e

def propagate_child_heritage(model, child_id, action="Attach", date_time_str=datetime.datetime.now().strftime("%Y-%m-%d %H:%M")):
    """Propagate an Attach/Detach action from a part up to its parents.

    Used by the attach/detach routes: after a child part is attached to or
    detached from a parent part, this records the action on every valid
    parent that references the child (via ``parentage_map`` column links)
    and on each such parent's grandparents. For each affected parent and
    grandparent it appends a line to the parent's ``comment`` (format
    ``"<Action> <ChildTable|child_id> <child_name> at YYYY-MM-DD HH:MM"``)
    and to the child's ``parent_history``. For ``Attach`` the child row's
    ``used`` flag becomes True, its ``detach_dca_upload_flag`` is reset to
    False when present, and the parent's link column is set to the child
    id; for ``Detach`` ``used`` becomes False and the parent link column
    is set to None. Parents whose ``status`` is ``"Disassemble"`` are
    skipped. Commits once at the end (rollback + re-raise on failure);
    model names from ``parentage_map`` are resolved with ``eval``.

    Args:
        model: SQLAlchemy model class of the child part.
        child_id: integer PK of the child part row.
        action: ``"Attach"`` or ``"Detach"`` (exact case enforced).
        date_time_str: timestamp label written into comment/history lines,
            defaulting to now; only the first 16 characters are used.

    Raises:
        ValueError: when ``action`` is not exactly ``"Attach"`` or
            ``"Detach"``.
        Exception: re-raised after ``db.session.rollback()`` when the
            final commit fails.
    """

    if action not in ("Attach", "Detach"):
        raise ValueError(
            "action must be 'Attach' or 'detach'"
        )
    print(f"Propagating {action} {model.__tablename__} {child_id}")

    try:
        child_record = (
            db.session.query(model)
            .filter(model.id == child_id, model.valid == True)
            .first()
        )

        if not child_record:
            flash("Child record not found, skipping propagation.", "danger")
            return

        def add_in_parent_comment(parent_record, child_record):
            """Append an Attach/Detach lineage line to a parent part's comment.

            Private helper of ``propagate_child_heritage`` (closes over its
            ``action`` and ``date_time_str``). Mutates ``parent_record`` in
            the session only; the single commit happens in the enclosing
            function. The child part's display name is read via the
            ``primary_part_map`` column of its table.

            Args:
                parent_record: ORM row of the parent (or grandparent) part
                    whose ``comment`` column gains the new line.
                child_record: ORM row of the child part being attached or
                    detached; only read, never written here.
            """

            parent_comment = getattr(parent_record, "comment")
            child_column = primary_part_map.get(child_record.__tablename__)

            # get child name from db
            child_id = getattr(child_record, child_column)
            child_history_str = f"{action} <{child_record.__tablename__}|{child_record.id}> {child_id} at {date_time_str[:16]}"

            if parent_comment:
                parent_comment += f"\n{child_history_str}"
            else:
                parent_comment = f"{child_history_str}"

            parent_comment = parent_comment.strip()

            setattr(parent_record, "comment", parent_comment)

        def add_in_child_parent_history(parent_record, child_record):
            """Append an Attach/Detach lineage line to a child's parent history.

            Private helper of ``propagate_child_heritage`` (closes over its
            ``action`` and ``date_time_str``). Mirrors
            ``add_in_parent_comment`` from the child's point of view:
            appends ``"<Action> in <ParentTable|parent_id> <part_name>
            at YYYY-MM-DD HH:MM"`` to the child part's ``parent_history``
            column (newlines separate entries; the result is stripped).
            The parent part's display name is read via the
            ``primary_part_map`` column of its table. Mutates
            ``child_record`` in the session only; the single commit happens
            in the enclosing function.

            Args:
                parent_record: ORM row of the parent part naming this
                    history entry; only read, never written here.
                child_record: ORM row of the child part whose
                    ``parent_history`` column (defaulting to ``""`` when
                    absent) gains the new line.
            """
            parent_column = primary_part_map.get(parent_record.__tablename__)
            parent_history_str = f"{action} in <{parent_record.__tablename__}|{parent_record.id}> {getattr(parent_record, parent_column)} at {date_time_str[:16]}"

            child_history = getattr(child_record, "parent_history", "")
            if child_history:
                child_history += f"\n{parent_history_str}"
            else:
                child_history = f"{parent_history_str}"

            child_history = child_history.strip()
            setattr(child_record, "parent_history", child_history)

        # get all parent models for this child type
        parents_list = parentage_map.get_parents(model.__tablename__)
        for parent_string in parents_list:
            parent_model = _resolve_model(parent_string)
            # columns in parent table pointing to this child
            column_names = parentage_map.get_columns(
                parent_string, model.__tablename__
            )
            for column_name in column_names:
                parent_records = (
                    db.session.query(parent_model)
                    .filter(
                        getattr(parent_model, column_name) == child_id,
                        parent_model.valid == True
                    )
                    .all()
                )
                if not parent_records:
                    flash("No parent records found, skipping.", "danger")
                    continue

                for parent_record in parent_records:
                    if parent_record.status == "Disassemble":
                        continue
                    detach_dca_upload_flag = getattr(
                        child_record,
                        "detach_dca_upload_flag",
                        None,
                    )

                    if action == "Attach":
                        child_record.used = True
                        if detach_dca_upload_flag is not None:
                            child_record.detach_dca_upload_flag = False
                        setattr(parent_record, column_name, child_id)

                    # pragma: no branch: action pre-validated to ("Attach", "Detach") above, so this elif is never False when reached (root AGENTS.md §12, Unreachable Code).
                    elif action == "Detach":  # pragma: no branch
                        child_record.used = False

                        setattr(
                            parent_record,
                            column_name,
                            None,
                        )

                    add_in_parent_comment(parent_record, child_record)
                    add_in_child_parent_history(parent_record, child_record)

                    grandparent_list = parentage_map.get_parents(parent_string)
                    for grandparent_string in grandparent_list:
                        grandparent_model = _resolve_model(grandparent_string)
                        grandparent_column_names = parentage_map.get_columns(
                            grandparent_string,
                            parent_string,
                        )
                        for grandparent_column_name in grandparent_column_names:
                            grandparent_records = (
                                db.session.query(grandparent_model)
                                .filter(
                                    getattr(
                                        grandparent_model,
                                        grandparent_column_name,
                                    )
                                    == parent_record.id,
                                    grandparent_model.valid == True,
                                )
                                .all()
                            )

                            for grandparent_record in grandparent_records:
                                add_in_parent_comment(grandparent_record, child_record)

        db.session.commit()

    except Exception as e:
        db.session.rollback()
        raise e


def propagate_parent_lineage(model, parent_id, action="Attach", date_time_str=datetime.datetime.now().strftime("%Y-%m-%d %H:%M")):
    """Propagate an action from a workflow/header row down to its child parts.

    Called after a new workflow row (e.g. SensorGluingTable,
    SkeletonTable, HybridGluingTable) is committed, and from the
    detach/invalidate/disassemble routes. Walks the header row's child
    link columns via ``parentage_map``; for every linked valid child part
    it flips the ``used`` flag (True on ``Attach`` — except stump-bridge
    children, which are deliberately left as-is — False on ``Detach``,
    ``Invalidate`` and ``Disassemble``), resets the child's
    ``detach_dca_upload_flag`` to False on ``Attach`` when the column
    exists, and appends a line to the child's ``parent_history`` (format
    ``"<Action> in <ParentTable|parent_id> <part_name> at ..."`` naming
    the parent via ``primary_part_map``). One commit at the end (rollback +
    re-raise on failure). Children with a null link column or no valid row
    are skipped with a flash message; model names are resolved with
    ``eval``.

    Args:
        model: SQLAlchemy model class of the parent (workflow) row.
        parent_id: integer PK of the parent row.
        action: one of ``"Attach"``, ``"Detach"``, ``"Invalidate"``,
            ``"Disassemble"`` (exact case enforced).
        date_time_str: timestamp label appended to history lines,
            defaulting to now; only the first 16 characters are used.

    Raises:
        ValueError: when ``action`` is not one of the four allowed
            values.
        Exception: re-raised after ``db.session.rollback()`` when the
            final commit fails.
    """
    if action in ["Attach", "Detach", "Invalidate", "Disassemble"]:
        pass
    else:
        raise ValueError("action must be 'Attach', 'Detach', 'Invalidate' or 'Disassemble'")
    try:
        # print whats we are trying to query
        parent_record = (
            db.session.query(model)
            .filter(model.id == parent_id, model.valid == True)
            .first()
        )  # fetch parent row once

        if not parent_record:
            flash("Parent record not found, skipping propagation.", "danger")
            return

        children_list = parentage_map.get_children(model.__tablename__)

        for child_string in children_list:

            child_model = _resolve_model(child_string)

            child_column_names = parentage_map.get_columns(model.__tablename__, child_string)

            for child_column_name in child_column_names:

                # dynamically read child id from parent row
                child_id = getattr(parent_record, child_column_name)

                if child_id is None:
                    flash("Child ID is None, skipping propagation.", "danger")
                    continue

                # query child table
                child_record = (
                    db.session.query(child_model)
                    .filter(child_model.id == child_id, child_model.valid == True)
                    .first()
                )

                if not child_record:
                    flash("Child record not found, skipping propagation.", "danger")
                    continue

                detach_dca_upload_flag = getattr(child_record, "detach_dca_upload_flag", None)

                if action == "Attach":
                    if "stumpbridge" in child_record.__tablename__.lower():
                        pass
                    else:
                        child_record.used = True
                    if detach_dca_upload_flag is not None: # can either to True or False
                        child_record.detach_dca_upload_flag = False
                # pragma: no branch: action pre-validated to ("Attach", "Detach", "Invalidate", "Disassemble") above, so this elif is never False when reached (root AGENTS.md §12, Unreachable Code).
                elif action == "Detach" or action == "Invalidate" or action == "Disassemble":  # pragma: no branch
                    child_record.used = False

                primary_part = primary_part_map.get(parent_record.__tablename__, None)
                part_name = getattr(parent_record, primary_part, None)
                parent_history_str = f"{action} in <{parent_record.__tablename__}|{parent_record.id}> {part_name} at {date_time_str[:16]}"
                existing_parent_history = child_record.parent_history or ""
                print(f"existing_parent_history: {existing_parent_history}")

                child_record.parent_history = "\n".join(
                    filter(None, [existing_parent_history, parent_history_str])
                ).strip()

        db.session.commit()

    except Exception as e:
        db.session.rollback()
        raise e


def save_visual_data_to_db(form_dict, material_list):
    """Insert one visual-inspection (V-) row for a part and commit.

    Called by the visual-inspection routes with the
    ``FORM_MAPPING_VISUAL_INSPECTION`` entry for the material type. Saves a
    DateTimeTable row, a TempHumiDewTable row (dew point computed here),
    and then a row in the V-table ``material_list[3]`` linking the part id
    via column ``material_list[1]``, with ``valid`` True. Unknown keys are
    filtered against the V-table columns. Debug leftover: the working
    datetime is saved a second time inside a ``print()`` call, inserting a
    duplicate DateTimeTable row per save (see
    DOCSTRING_QUESTIONS-savedict.md). Commits itself; on failure rolls
    back and re-raises. No elog entry is written here.

    Args:
        form_dict: form data dict; expected keys include ``files``,
            ``comment``, ``working_datetime``, ``material_id``,
            ``station``, ``temp``, ``humidity``.
        material_list: ``[form_class, part_id_column_name, part_model,
            v_model]`` entry of ``FORM_MAPPING_VISUAL_INSPECTION``.

    Returns:
        The inserted V-table model instance.

    Raises:
        ValueError: when ``material_list[1]`` is not a column of
            ``material_list[3]``.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    visual_data = {
        "files": form_dict.get("files", None),
        "comment": form_dict.get("comment", ""),
        "date_time_id": save_datetime_to_db(form_dict.get("working_datetime")),
        "user_id": get_current_user_id(),
        material_list[1]: form_dict.get("material_id"),
        "station_id": form_dict.get("station"),
        "temp_humi_dew_id": save_temp_humi_dew_to_db(
            {
                "temperature": form_dict.get("temp", 0.0),
                "humidity": form_dict.get("humidity", 0.0),
                "dew_point": calculate_dew_point(
                    form_dict.get("temp", 0.0), form_dict.get("humidity", 0.0)
                ),
            }
        ),
        "valid": True,
    }
    valid_fields = {column.name for column in material_list[3].__table__.columns}
    print(valid_fields)
    if material_list[1] not in valid_fields:
        raise ValueError(
            f"Invalid field name '{material_list[1]}' for table {material_list[3].__tablename__}"
        )
    filtered_data = {k: v for k, v in visual_data.items() if k in valid_fields}
    visual_record = material_list[3](**filtered_data)

    try:
        db.session.add(visual_record)
        db.session.commit()
        return visual_record
    except Exception as e:
        db.session.rollback()
        raise e


def save_kapton_gluing_data(data_dict):
    """Save a kapton-gluing workflow row and commit.

    Creates KaptonGluingTable (date/time, environment, user, sensor,
    kapton strips, jig, station, glue batch ids, comment, files as a
    comma-separated string) and commits it. Then updates the sensor's
    ``sensor_position`` and ``sensor_orientation`` via :func:`update_record`
    (each call commits itself), and appends an ElogTable entry. Files are
    stored as text only — no bytes are written to disk here (the kapton
    route's multi-file upload path is unreachable today). The glow point:
    ``cooling_point`` comes from form ``data_dict`` with no default, so a
    missing value passes ``None`` through.

    Args:
        data_dict: form data dict expected to carry
            ``working_datetime``, ``temp``, ``dew_point``, ``humidity``,
            ``cooling_point``, ``files``, ``comment``, ``part_A_batch_no``,
            ``part_B_batch_no``, ``glue_prepared_at``, ``sensor_id``,
            ``kapton_long_strips``, ``kapton_short_strips``, ``jig_id``,
            ``station_id``, ``sensor_position``, ``sensor_orientation``.

    Returns:
        None (returns implicitly; the inserted row's ids are stamped on
        companion rows inside the call chain).

    Raises:
        ValueError: from ``save_datetime_to_db`` if ``working_datetime`` is
            missing or malformed.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure of any step.
    """
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    user_id = get_current_user_id()
    kapton_gluing_record = KaptonGluingTable(
        cooling_point=data_dict.get("cooling_point"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment", ""),
        glue_part_A_id=int(data_dict.get("part_A_batch_no")),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no")),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        date_time_id=date_time_id,  # Ensure this is correctly set
        user_id=user_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
        sensor_id=int(data_dict.get("sensor_id")),  # Convert to int
        kapton_long_strips_id=int(
            data_dict.get("kapton_long_strips")
        ),  # Convert to int
        kapton_short_strips_id=int(
            data_dict.get("kapton_short_strips")
        ),  # Convert to int
        jig_id=int(data_dict.get("jig_id")),  # Convert to int
        station_id=int(data_dict.get("station_id")),  # Ensure correct type
    )
    try:
        db.session.add(kapton_gluing_record)
        db.session.commit()
        update_record(
            SensorTable,
            kapton_gluing_record.sensor_id,
            "sensor_position",
            data_dict.get("sensor_position"),
        )
        update_record(
            SensorTable,
            kapton_gluing_record.sensor_id,
            "sensor_orientation",
            data_dict.get("sensor_orientation"),
        )
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=KaptonGluingTable.__tablename__,
            table_rows=kapton_gluing_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_sensor_hv_tail_bonding_data(data_dict):
    """Save a sensor HV-tail bonding workflow row and commit.

    Creates SensorHVTailBondingTable (sensor, jig, bond wire, wire bonder
    wedge tool, station, comment, files, date/time and environment rows)
    and commits it, then appends an ElogTable entry. Files are stored as
    text only — no file bytes are written to disk here. ID fields are
    coerced with ``int()``; a missing id raises ValueError before any
    insert. Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``sensor_id``, ``jig_id``, ``bond_wire_id``,
            ``wire_bonder_wedge_tool_id``, ``station_id``, ``comment``,
            ``files``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    sensor_hv_tail_bonding_record = SensorHVTailBondingTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        sensor_id=int(data_dict.get("sensor_id")),
        jig_id=int(data_dict.get("jig_id")),
        bond_wire_id=int(data_dict.get("bond_wire_id")),
        wire_bonder_wedge_tool_id=int(data_dict.get("wire_bonder_wedge_tool_id")),
        station_id=int(data_dict.get("station_id")),
        comment=data_dict.get("comment", ""),
        files=data_dict.get("files", None),
        user_id=user_id,
    )
    try:
        db.session.add(sensor_hv_tail_bonding_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SensorHVTailBondingTable.__tablename__,
            table_rows=sensor_hv_tail_bonding_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_sensor_hv_tail_encapsulation_data(data_dict):
    """Save a sensor HV-tail encapsulation workflow row and commit.

    Creates SensorHVTailEncapsulationTable (sensor, jig, glue part A/B
    batch ids, glue preparation time, station, comment, files, plus
    date/time and environment rows) and commits it, then appends an
    ElogTable entry. No part ``used`` flags are touched here — the sensor
    is not marked consumed by encapsulation. ID fields are coerced with
    ``int()``; a missing id raises ValueError before any insert. Commits
    itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``sensor_id``, ``jig_id``, ``glue_part_A_id``,
            ``glue_part_B_id``, ``glue_prepared_at``, ``station_id``,
            ``comment``, ``files``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    sensor_hv_tail_encapsulation_record = SensorHVTailEncapsulationTable(
        comment=data_dict.get("comment", ""),
        files=data_dict.get("files", None),
        sensor_id=int(data_dict.get("sensor_id")),
        jig_id=int(data_dict.get("jig_id")),
        glue_part_A_id=int(data_dict.get("glue_part_A_id")),
        glue_part_B_id=int(data_dict.get("glue_part_B_id")),
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        station_id=int(data_dict.get("station_id")),
        date_time_id=date_time_id,
        temp_humi_dew_id=temp_humi_dew_id,
        user_id=user_id,
    )
    try:
        db.session.add(sensor_hv_tail_encapsulation_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SensorHVTailEncapsulationTable.__tablename__,
            table_rows=sensor_hv_tail_encapsulation_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_hv_data(data_dict):
    """Save a sensor HV-test workflow row and commit.

    Creates HVTable (sensor, station, HV CSV text, optional files,
    comment, date/time and environment rows) and commits it, then appends
    an ElogTable entry. ``hv_csv`` holds the CSV payload text, ``files``
    any uploaded file paths stored as a comma-separated string; no file
    bytes are written here. Commits itself; on failure rolls back and
    re-raises.

    Args:
        data_dict: form data dict expected to carry ``working_datetime``,
            ``temp``, ``dew_point``, ``humidity``, ``hv_csv``, ``files``,
            ``comment``, ``station_id``, ``sensor_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` (missing/malformed
            ``working_datetime``).
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    hv_record = HVTable(
        hv_csv=data_dict.get("hv_csv", None),
        files=data_dict.get("files", None),  # Mapping 'image' to 'optional_file'
        comment=data_dict.get("comment", ""),
        date_time_id=date_time_id,
        user_id=user_id,
        station_id=int(data_dict.get("station_id")),
        sensor_id=int(data_dict.get("sensor_id")),
        temp_humi_dew_id=temp_humi_dew_id,
    )

    try:
        db.session.add(hv_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=HVTable.__tablename__,
            table_rows=hv_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_iv_data(data_dict):
    """Save a sensor IV-test workflow row and commit.

    Creates IVTable (sensor, station, IV CSV text, optional files,
    comment, date/time and environment rows) and commits it, then appends
    an ElogTable entry. ``iv_csv`` holds the CSV payload text. ID fields
    are coerced with ``int()``. Commits itself; on failure rolls back and
    re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``, ``iv_csv``,
            ``files``, ``comment``, ``sensor_id``, ``station_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    iv_record = IVTable(
        iv_csv=data_dict.get("iv_csv"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment", ""),
        date_time_id=date_time_id,
        user_id=user_id,
        sensor_id=int(data_dict.get("sensor_id")),
        station_id=int(data_dict.get("station_id")),
        temp_humi_dew_id=temp_humi_dew_id,
    )

    try:
        db.session.add(iv_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=IVTable.__tablename__,
            table_rows=iv_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_sensor_gluing(data_dict):
    """Save a sensor-gluing workflow row, then propagate used flags.

    Creates SensorGluingTable (module, module spacing in mm parsed by
    stripping the ``"mm"`` suffix, cooling point, bottom/top sensors, main
    bridges L/R, stump bridges SEH/GB, jig, module carrier, station, glue
    batch ids, comment, files) and commits it. Then calls
    :func:`propagate_parent_lineage` with the new row, which marks the
    linked child parts (sensors, bridges, jig, carrier) ``used`` True and
    appends to their ``parent_history``; that helper commits itself too.
    Finally appends an ElogTable entry for the insert. A stump-bridge GB
    id of None is stored as 0. Commits itself; on failure rolls back and
    re-raises.

    Args:
        data_dict: form data dict expected to carry ``module_spacing``,
            ``temp``, ``dew_point``, ``humidity``, ``working_datetime``,
            ``module_id``, ``cooling_point``, ``files``, ``comment``,
            ``bottom_sensor_id``, ``top_sensor_id``, ``main_bridge_L_id``,
            ``main_bridge_R_id``, ``stump_bridge_seh_id``,
            ``stump_bridge_gb_id``, ``jig_id``, ``module_carrier_id``,
            ``station_id``, ``part_A_batch_no``, ``part_B_batch_no``,
            ``glue_prepared_at``.

    Raises:
        ValueError: from ``save_datetime_to_db``, ``float()``/``int()``
            coercion, or lineage action validation.
        Exception: re-raised after ``db.session.rollback()`` on failure of
            the row insert or a later step.
    """
    module_spacing = float(data_dict.get("module_spacing").replace("mm", ""))
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    sensor_gluing_record = SensorGluingTable(
        module_id=data_dict.get("module_id"),
        module_spacing=module_spacing,
        cooling_point=data_dict.get("cooling_point"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment", ""),
        bottom_sensor_id=int(data_dict.get("bottom_sensor_id")),  # Convert to int
        top_sensor_id=int(data_dict.get("top_sensor_id")),  # Convert to int
        main_bridge_L_id=int(data_dict.get("main_bridge_L_id")),  # Convert to int
        main_bridge_R_id=int(data_dict.get("main_bridge_R_id")),  # Convert to int
        stump_bridge_seh_id=int(data_dict.get("stump_bridge_seh_id"),),  # Convert to int
        stump_bridge_gb_id=int(data_dict.get("stump_bridge_gb_id") or 0),  # Convert to int
        jig_id=int(data_dict.get("jig_id")),  # Convert to int
        module_carrier_id=int(data_dict.get("module_carrier_id")),  # Convert to int
        station_id=int(data_dict.get("station_id")),  # Convert to int
        glue_part_A_id=int(data_dict.get("part_A_batch_no")),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no")),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        date_time_id=date_time_id,  # Ensure this is correctly set
        user_id=user_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
    )

    try:
        db.session.add(sensor_gluing_record)  # Add record to session
        db.session.commit()  # Commit transaction

        propagate_parent_lineage(
            SensorGluingTable, sensor_gluing_record.id, date_time_str=data_dict.get("working_datetime").replace("T"," ")
        )

        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SensorGluingTable.__tablename__,
            table_rows=sensor_gluing_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_needle_data(data_dict):
    """Save a needle-metrology workflow row and commit.

    Creates NeedleMetrologyTable (delta_x/delta_y in parsed floats,
    rotation, top/bottom CSV file references, optional files, comment,
    date/time and environment rows) and commits it, then appends an
    ElogTable entry. Note the form key ``module_id`` is stored into the
    ``sensor_gluing_id`` column. Commits itself; on failure rolls back
    and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``delta_x``, ``delta_y``, ``rotation``, ``top_csv_file``,
            ``bottom_csv_file``, ``files``, ``comment``, ``module_id``
            (stored as ``sensor_gluing_id``), ``jig_id``, ``station_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``float()``/``int()``
            coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    needle_metrology_record = NeedleMetrologyTable(
        user_id=user_id,  # Ensure this is correctly set
        delta_x=float(data_dict.get("delta_x")),
        delta_y=float(data_dict.get("delta_y")),
        rotation=float(data_dict.get("rotation")),
        top_csv_file=data_dict.get("top_csv_file"),
        bottom_csv_file=data_dict.get("bottom_csv_file"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment", ""),
        date_time_id=date_time_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
        sensor_gluing_id=int(data_dict.get("module_id")),  # Convert to int
        jig_id=int(data_dict.get("jig_id")),  # Convert to int
        station_id=int(data_dict.get("station_id")),  # Convert to int
    )

    try:
        db.session.add(needle_metrology_record)  # Add to session
        db.session.commit()  # Commit transaction
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=NeedleMetrologyTable.__tablename__,
            table_rows=needle_metrology_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_skeleton_data(data_dict):
    """Save a skeleton assembly workflow row, then propagate used flags.

    Creates SkeletonTable (skeleton label ``skeleton_id``, FEH L/R, SEH,
    VTRx, ground balancer, carrier, SEH/GB bending tools, files, comment,
    date/time and environment rows) and commits it. Then calls
    :func:`propagate_parent_lineage` with the new row, which marks the
    linked child parts ``used`` True and appends to their
    ``parent_history``; that helper commits itself. Finally appends an
    ElogTable entry for the insert. ID fields are coerced with
    ``int()``. Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``skeleton_id``, ``comment``, ``feh_L_id``, ``feh_R_id``,
            ``seh_id``, ``vtrx_id``, ``ground_balancer_id``,
            ``carrier_id``, ``bending_tool_seh_id``,
            ``bending_tool_gb_id``, ``files``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on failure of
            the row insert or a later step.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    skeleton_record = SkeletonTable(
        skeleton_id=data_dict.get("skeleton_id"),
        comment=data_dict.get("comment", ""),
        feh_L_id=int(data_dict.get("feh_L_id")),
        feh_R_id=int(data_dict.get("feh_R_id")),
        seh_id=int(data_dict.get("seh_id")),
        vtrx_id=int(data_dict.get("vtrx_id")),
        ground_balancer_id=int(data_dict.get("ground_balancer_id")),
        carrier_id=int(data_dict.get("carrier_id")),
        bending_tool_seh_id=int(data_dict.get("bending_tool_seh_id")),
        bending_tool_gb_id=int(data_dict.get("bending_tool_gb_id")),
        files=data_dict.get("files"),
        date_time_id=date_time_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
        user_id=user_id,  # Ensure this is correctly set
    )
    try:
        db.session.add(skeleton_record)  # Add to session
        db.session.commit()

        #parent_history_str = f"Attached in <{SkeletonTable.__tablename__}|{skeleton_record.id}> {data_dict.get('skeleton_id')}"
        propagate_parent_lineage(
            SkeletonTable, skeleton_record.id, date_time_str=data_dict.get("working_datetime").replace("T", " ")
        )

        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SkeletonTable.__tablename__,
            table_rows=skeleton_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_skeleton_test_data(data_dict):
    """Save a skeleton-test (GIPHT) workflow row and commit.

    Creates SkeletonTestTable (skeleton label ``skeleton_id`` as text,
    station, GIPHT version, arduino/LV YAML file references, ROOT file,
    files, comment, date/time and environment rows) and commits it, then
    appends an ElogTable entry. Unlike the assembly saves this does NOT
    call any lineage propagation (no used-flag changes). Commits itself;
    on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``skeleton_id``, ``comment``, ``station_id``,
            ``gipht_version``, ``arduino_yml_file``, ``lv_yml_file``,
            ``root_file``, ``files``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    skeleton_test_record = SkeletonTestTable(
        skeleton_id=data_dict.get("skeleton_id"),
        comment=data_dict.get("comment", ""),
        station_id=int(data_dict.get("station_id")),
        gipht_version=data_dict.get("gipht_version"),
        arduino_yml_file=data_dict.get("arduino_yml_file"),
        lv_yml_file=data_dict.get("lv_yml_file"),
        root_file=data_dict.get("root_file"),
        files=data_dict.get("files"),
        date_time_id=date_time_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
        user_id=user_id,  # Ensure this is correctly set
    )
    try:
        db.session.add(skeleton_test_record)  # Add to session
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SkeletonTestTable.__tablename__,
            table_rows=skeleton_test_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_hybrid_gluing_data(data_dict):
    """Save a hybrid-gluing workflow row, then propagate used flags.

    Creates HybridGluingTable (module, sensor gluing, skeleton, glue part
    A/B batch ids defaulting to 0, glue preparation time, station, jig,
    files, comment, date/time and environment rows) and commits it. Then
    calls :func:`propagate_parent_lineage` with the new row, which marks
    the linked child parts ``used`` True and appends to their
    ``parent_history``; that helper commits itself. Finally appends an
    ElogTable entry for the insert. Commits itself; on failure rolls back
    and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``, ``files``,
            ``comment``, ``module_id``, ``sensor_gluing_id``,
            ``skeleton_id``, ``part_A_batch_no``, ``part_B_batch_no``,
            ``glue_prepared_at``, ``station_id``, ``jig_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on failure of
            the row insert or a later step.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    hybrid_gluing_record = HybridGluingTable(
        files=data_dict.get("files", None),
        comment=data_dict.get("comment", ""),
        module_id=data_dict.get("module_id"),  # If module_id should be module_id
        sensor_gluing_id=data_dict.get("sensor_gluing_id"),
        skeleton_id=data_dict.get("skeleton_id"),
        glue_part_A_id=int(data_dict.get("part_A_batch_no", 0)),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no", 0)),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        station_id=int(data_dict.get("station_id")),
        jig_id=int(data_dict.get("jig_id")),
        date_time_id=date_time_id,  # Ensure date_time_id is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure tempid is correctly set
        user_id=user_id,  # Ensure user_id is correctly set
    )
    try:
        db.session.add(hybrid_gluing_record)  # Add to session
        db.session.commit()  # Commit transaction

        #parent_history_str = f"Attached in <{HybridGluingTable.__tablename__}|{hybrid_gluing_record.id}>"
        propagate_parent_lineage(
            HybridGluingTable, hybrid_gluing_record.id, date_time_str=data_dict.get("working_datetime").replace("T"," ")
        )

        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=HybridGluingTable.__tablename__,
            table_rows=hybrid_gluing_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_module_encapsulation_data(data_dict):
    """Save a module-encapsulation workflow row and commit.

    Creates ModuleEncapsulationTable (hybrid gluing, glue part A/B batch
    ids, glue preparation time, encapsulation side, jig, station, files,
    comment, date/time and environment rows) and commits it, then appends
    an ElogTable entry. No lineage propagation (no used-flag changes).
    Missing environment values default to -999 rather than 0.0, marking
    "not recorded". Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``hybrid_gluing_id``, ``glue_part_A_id``, ``glue_part_B_id``,
            ``glue_prepared_at``, ``encapsulation_side``, ``jig_id``,
            ``station_id``, ``files``, ``comment``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", -999),
            "dew_point": data_dict.get("dew_point", -999),
            "humidity": data_dict.get("humidity", -999),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    # Create a new database entry for Module Encapsulation
    module_encapsulation_record = ModuleEncapsulationTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        user_id=user_id,
        hybrid_gluing_id=int(data_dict.get("hybrid_gluing_id")),
        glue_part_A_id=int(data_dict.get("glue_part_A_id")),
        glue_part_B_id=int(data_dict.get("glue_part_B_id")),
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        encapsulation_side=data_dict.get("encapsulation_side"),
        jig_id=int(data_dict.get("jig_id")),
        station_id=int(data_dict.get("station_id")),
        files=data_dict.get("files"),
        comment=data_dict.get("comment"),
    )

    try:
        # Add to session and commit
        db.session.add(module_encapsulation_record)
        db.session.commit()  # Commit transaction
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=ModuleEncapsulationTable.__tablename__,
            table_rows=module_encapsulation_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_module_encapsulation_glue_height_test_data(data_dict):
    """Save a glue-height-test workflow row and commit.

    Creates a ModuleEncapsulationGlueHeightTestTable row (module
    encapsulation, tested side, pass/fail flag, height-test payload,
    files, comment, date/time and environment rows) and commits it, then
    appends an ElogTable entry. ``test_passed`` is coerced with ``bool()``.
    Missing environment values default to -999 ("not recorded"). Unlike
    most ``save_*`` functions this returns the inserted model instance.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``module_encapsulation_id``, ``test_side``, ``test_passed``,
            ``height_test``, ``jig_id``, ``files``, ``comment``.

    Returns:
        The inserted ModuleEncapsulationGlueHeightTestTable instance.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", -999),
            "dew_point": data_dict.get("dew_point", -999),
            "humidity": data_dict.get("humidity", -999),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    # Create a new database entry for Module Encapsulation
    module_encapsulation_glue_height_test_record = (
        ModuleEncapsulationGlueHeightTestTable(
            temp_humi_dew_id=temp_humi_dew_id,
            date_time_id=date_time_id,
            user_id=user_id,
            module_encapsulation_id=int(data_dict.get("module_encapsulation_id")),
            test_side=data_dict.get("test_side"),
            test_passed=bool(data_dict.get("test_passed")),
            height_test=data_dict.get("height_test"),
            jig_id=int(data_dict.get("jig_id")),
            files=data_dict.get("files"),
            comment=data_dict.get("comment"),
        )
    )

    try:
        # Add to session and commit
        db.session.add(module_encapsulation_glue_height_test_record)
        db.session.commit()  # Commit transaction
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=ModuleEncapsulationGlueHeightTestTable.__tablename__,
            table_rows=module_encapsulation_glue_height_test_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e

    return module_encapsulation_glue_height_test_record


def save_pull_test_data(data_dict):
    """Save a hybrid pull-test workflow row and commit.

    Creates PullTestTable (hybrid gluing, station, jig, quadrant, Excel
    file reference, optional files, comment, date/time and environment
    rows) and commits it, then appends an ElogTable entry. No lineage
    propagation. Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``hybrid_gluing_id``, ``station_id``, ``jig_id``,
            ``comment``, ``quadrant``, ``excel_file``, ``files``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    pull_test_record = PullTestTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        hybrid_gluing_id=int(data_dict.get("hybrid_gluing_id")),
        station_id=int(data_dict.get("station_id")),
        jig_id=int(data_dict.get("jig_id")),
        comment=data_dict.get("comment"),
        quadrant=data_dict.get("quadrant"),
        excel_file=data_dict.get("excel_file"),
        files=data_dict.get("files"),
        user_id=user_id,
    )

    try:
        # Add to session and commit
        db.session.add(pull_test_record)
        db.session.commit()  # Commit transaction
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=PullTestTable.__tablename__,
            table_rows=pull_test_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_sensor_hv_tail_pull_test_data(data_dict):
    """Save a sensor HV-tail pull-test workflow row and commit.

    Creates SensorHVTailPullTestTable (sensor, Excel file reference,
    optional files, comment, date/time and environment rows) and commits
    it, then appends an ElogTable entry. No lineage propagation. This
    variant stores ``station_id`` and ``jig_id`` uncoerced (no ``int()``
    conversion), unlike the hybrid pull-test save. Commits itself; on
    failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``sensor_id``, ``station_id``, ``jig_id``, ``comment``,
            ``files``, ``excel_file``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the ``int()`` coercion.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", 0.0),
            "dew_point": data_dict.get("dew_point", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    pull_test_record = SensorHVTailPullTestTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        sensor_id=int(data_dict.get("sensor_id")),
        station_id=data_dict.get("station_id"),
        jig_id=data_dict.get("jig_id"),
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        excel_file=data_dict.get("excel_file"),
        user_id=user_id,
    )

    try:
        # Add to session and commit
        db.session.add(pull_test_record)
        db.session.commit()  # Commit transaction
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=SensorHVTailPullTestTable.__tablename__,
            table_rows=pull_test_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_wire_bonding_data(data_dict):
    """Save a wire-bonding workflow row and commit.

    Creates WireBondingTable (hybrid gluing, station, top/bottom jigs,
    bond wire, wire bonder wedge tool, comment, files, date/time and
    environment rows) and commits it, then appends an ElogTable entry. No
    lineage propagation and no ``int()`` coercion — ids are stored as
    given. Note the environment keys differ from the other saves:
    ``temperature`` and ``dewpoint`` (no underscore for the latter).
    Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temperature``,
            ``dewpoint``, ``humidity``, ``working_datetime``,
            ``hybrid_gluing_id``, ``station_id``, ``comment``, ``files``,
            ``top_jig_id``, ``bottom_jig_id``, ``bond_wire_id``,
            ``wire_bonder_wedge_tool_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` (missing/malformed
            ``working_datetime``).
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temperature", 0.0),
            "dew_point": data_dict.get("dewpoint", 0.0),
            "humidity": data_dict.get("humidity", 0.0),
        }
    )

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()

    wire_bonding_record = WireBondingTable(
        hybrid_gluing_id=data_dict.get("hybrid_gluing_id"),
        station_id=data_dict.get("station_id"),
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        top_jig_id=data_dict.get("top_jig_id"),
        bottom_jig_id=data_dict.get("bottom_jig_id"),
        bond_wire_id=data_dict.get("bond_wire_id"),
        wire_bonder_wedge_tool_id=data_dict.get("wire_bonder_wedge_tool_id"),
        user_id=user_id,
    )

    try:
        db.session.add(wire_bonding_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=WireBondingTable.__tablename__,
            table_rows=wire_bonding_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_noise_Gipht_data(data_dict):
    """Save a noise-test (GIPHT) workflow row and commit.

    Creates NoiseTestGiphtTable (hybrid gluing, station, GIPHT version,
    run/test type, test path, ROOT and arduino/HV/LV/IV YAML file
    references, optional files, comment, date/time and environment rows)
    and commits it, then appends an ElogTable entry. Rows inserted here
    are later matched to grader XML files by
    :func:`refresh_lookup_tables`, which stores their ids in
    ``NOISE_LOOKUP`` for PotatoTable linking. Missing environment values
    default to -999 ("not recorded"). Commits itself; on failure rolls
    back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``temp``,
            ``dew_point``, ``humidity``, ``working_datetime``,
            ``hybrid_gluing_id``, ``station_id``, ``gipht_version``,
            ``run_type``, ``test_type``, ``test_path``, ``comment``,
            ``files``, ``root_file``, ``arduino_yml_file``,
            ``hv_yml_file``, ``lv_yml_file``, ``iv_yml_file``.

    Raises:
        ValueError: from ``save_datetime_to_db`` (missing/malformed
            ``working_datetime``).
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": data_dict.get("temp", -999),
            "dew_point": data_dict.get("dew_point", -999),
            "humidity": data_dict.get("humidity", -999),
        }
    )
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    noise_test_Gipht_record = NoiseTestGiphtTable(
        date_time_id=date_time_id,
        user_id=user_id,
        temp_humi_dew_id=temp_humi_dew_id,
        hybrid_gluing_id=data_dict.get("hybrid_gluing_id"),
        station_id=data_dict.get("station_id"),
        gipht_version=data_dict.get("gipht_version"),
        run_type=data_dict.get("run_type"),
        test_type=data_dict.get("test_type"),
        test_path=data_dict.get("test_path"),
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        root_file=data_dict.get("root_file"),
        arduino_yml_file=data_dict.get("arduino_yml_file"),
        hv_yml_file=data_dict.get("hv_yml_file"),
        lv_yml_file=data_dict.get("lv_yml_file"),
        iv_yml_file=data_dict.get("iv_yml_file"),
    )
    try:
        db.session.add(noise_test_Gipht_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=NoiseTestGiphtTable.__tablename__,
            table_rows=noise_test_Gipht_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_module_final_data(data_dict):
    """Save a module-final (module pipeline completion) row and commit.

    Creates ModuleFinalTable (module name, production date derived by
    re-parsing ``working_datetime`` as ``YYYY-MM-DDTHH:MM``, status,
    files, comment, sensor gluing, date/time row, user) and commits it,
    then appends an ElogTable entry. No environment row and no lineage
    propagation. Because ``save_datetime_to_db`` commits before the
    re-parse runs, a malformed timestamp leaves an orphaned DateTimeTable
    row behind (see DOCSTRING_QUESTIONS-savedict.md). Commits itself; on
    failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``working_datetime``,
            ``module_name``, ``status``, ``files``, ``comment``,
            ``sensor_gluing_id``.

    Raises:
        ValueError: from ``save_datetime_to_db`` or the second
            ``strptime`` on ``working_datetime``.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    module_final_record = ModuleFinalTable(
        module_name=data_dict.get("module_name"),
        # "working_datetime" is string convert to datetime and get date
        production_date=datetime.datetime.strptime(
            data_dict.get("working_datetime"), "%Y-%m-%dT%H:%M"
        ).date(),
        status=data_dict.get("status"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment"),
        user_id=user_id,
        date_time_id=date_time_id,
        sensor_gluing_id=data_dict.get("sensor_gluing_id"),
    )
    try:
        db.session.add(module_final_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=ModuleFinalTable.__tablename__,
            table_rows=module_final_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_module_additional_comment_data(data_dict):
    """Save a free-form module comment row and commit.

    Creates ModuleAdditionalCommentTable (sensor gluing, comment, files)
    and commits it, then appends an ElogTable entry. The timestamp is
    always "now" (server time), not a form-supplied datetime. Commits
    itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``sensor_gluing_id``,
            ``comment``, ``files``.

    Raises:
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    date_time_id = save_datetime_to_db(
        datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")
    )
    user_id = get_current_user_id()
    module_additional_comment_record = ModuleAdditionalCommentTable(
        sensor_gluing_id=data_dict.get("sensor_gluing_id"),
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        user_id=user_id,
        date_time_id=date_time_id,
    )
    try:
        db.session.add(module_additional_comment_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=ModuleAdditionalCommentTable.__tablename__,
            table_rows=module_additional_comment_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_station_to_db(form_dict):
    """Insert a new test station row and commit.

    Creates StationTable (station name, location, files, comment, user,
    date/time row) and commits it, then appends an ElogTable entry. No
    environment row. Commits itself; on failure rolls back and re-raises.

    Args:
        form_dict: form data dict that must carry ``working_datetime``,
            ``station_name``, ``station_location``, ``files`` and
            ``comment`` (direct indexing, so missing keys raise KeyError).

    Raises:
        KeyError: when a required key is absent from ``form_dict``.
        ValueError: from ``save_datetime_to_db`` on a malformed timestamp.
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    date_time_id = save_datetime_to_db(form_dict["working_datetime"])
    user_id = get_current_user_id()
    station_record = StationTable(
        station_name=form_dict["station_name"],
        station_location=form_dict["station_location"],
        files=form_dict["files"],
        comment=form_dict["comment"],
        user_id=user_id,
        date_time_id=date_time_id,
    )

    try:
        db.session.add(station_record)
        db.session.commit()

        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="added",
            table_name=StationTable.__tablename__,
            table_rows=station_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_material_receiving_data_to_db(form_data_dict):
    """Insert a material-receiving common row plus one row per received
    part, and commit each stage.

    First validates the received date (strict ``YYYY-MM-DDTHH:MM``), then
    inserts a MaterialReceivingCommonTable row (received-from, PO number,
    material name, files, comment, user, date/time row, environment row,
    station, ``valid`` True) and commits it. Then, keyed on
    ``material_type``, builds one row per received id in the matching part
    table (SensorTable, FEHTable, SEHTable, VTRxTable,
    ModuleCarrierTable, GroundBalancerTable, JigTable, MainBridgeTable,
    StumpBridgeTable, KaptonStripsTable, GlueTable/BondWireTable with
    expiry dates, WireBonderWedgeToolTable), each linked back via
    ``material_receiver_common_id``, and commits all parts in a second
    ``add_all`` commit. Finally writes one ElogTable entry whose remark
    records the part type, count and id range. An unknown material type
    inserts only the common row (logged as "Unknown material type") with
    no elog entry. Glue/bond-wire lists must be aligned: mismatched
    ``material_ids``/``expiry_dates`` lengths silently drop the excess.
    New part rows start with ``used`` unset (False), so are immediately
    available for workflows. Commits itself at both stages; the rollback
    in the except block cannot undo an already-committed common row.

    Args:
        form_data_dict: dict with ``common_data`` (``date``,
            ``received_from``, ``po_number``, ``files``,
            ``material_comment``, ``temperature``, ``humidity``,
            ``station_id``), ``material_type`` and ``material_data``
            (``material_ids`` list; plus ``expiry_dates`` list for Glue
            and Bond Wire).

    Raises:
        ValueError: when the date is missing or not in the expected
            format.
        KeyError: when a required ``common_data`` key is absent.
        Exception: re-raised after ``db.session.rollback()`` on failure
            of a staged commit.
    """
    received_datetime_value = form_data_dict["common_data"].get("date")
    if received_datetime_value:
        try:
            received_datetime_value = datetime.datetime.strptime(
                received_datetime_value, "%Y-%m-%dT%H:%M"
            )
        except ValueError:
            raise ValueError(
                f"The 'received_date' must be in 'YYYY-MM-DD HH:MM AM' format. Current input: {received_datetime_value}"
            )
    else:
        raise ValueError("The 'received_date' field is required.")
    date_time_id = save_datetime_to_db(form_data_dict["common_data"]["date"])
    user_id = get_current_user_id()
    material_data = {
        "received_from": form_data_dict["common_data"]["received_from"],
        "po_number": form_data_dict["common_data"]["po_number"],
        "material_name": form_data_dict["material_type"],
        "files": form_data_dict["common_data"]["files"],
        "comment": form_data_dict["common_data"]["material_comment"],
        "user_id": user_id,
        "date_time_id": date_time_id,
        "temp_humi_dew_id": save_temp_humi_dew_to_db(
            {
                "temperature": (
                    form_data_dict["common_data"]["temperature"]
                    if form_data_dict["common_data"]["temperature"]
                    else -999
                ),
                "dew_point": calculate_dew_point(
                    form_data_dict["common_data"]["temperature"],
                    form_data_dict["common_data"]["humidity"],
                ),
                "humidity": (
                    form_data_dict["common_data"]["humidity"]
                    if form_data_dict["common_data"]["humidity"]
                    else -999
                ),
            }
        ),
        "station_id": form_data_dict["common_data"]["station_id"],
        "valid": True,
    }
    valid_fields = {
        column.name for column in MaterialReceivingCommonTable.__table__.columns
    }
    filtered_data = {k: v for k, v in material_data.items() if k in valid_fields}
    material_record = MaterialReceivingCommonTable(**filtered_data)
    try:
        db.session.add(material_record)
        db.session.commit()
        material_common_id = material_record.id
        materials = None
        if form_data_dict["material_type"] == "Sensor":
            materials = [
                SensorTable(
                    sensor_id=sensor_id,
                    sensor_position=None,
                    sensor_orientation=None,
                    material_receiver_common_id=material_common_id,
                )
                for sensor_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "FEH":
            materials = [
                FEHTable(
                    feh_id=feh_id,
                    material_receiver_common_id=material_common_id,
                )
                for feh_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "SEH":
            materials = [
                SEHTable(
                    seh_id=seh_id,
                    material_receiver_common_id=material_common_id,
                )
                for seh_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "VTRx":
            materials = [
                VTRxTable(
                    vtrx_id=vtrx_id,
                    material_receiver_common_id=material_common_id,
                )
                for vtrx_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Module Carrier":
            materials = [
                ModuleCarrierTable(
                    module_carrier_id=module_carrier_id,
                    material_receiver_common_id=material_common_id,
                )
                for module_carrier_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Ground Balancer":
            materials = [
                GroundBalancerTable(
                    ground_balancer_id=ground_balancer_id,
                    material_receiver_common_id=material_common_id,
                )
                for ground_balancer_id in form_data_dict["material_data"][
                    "material_ids"
                ]
            ]

        elif form_data_dict["material_type"] == "Jig":
            materials = [
                JigTable(
                    name=jig_name,
                    material_receiver_common_id=material_common_id,
                    user_id=get_current_user_id(),
                )
                for jig_name in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Main Bridge":
            materials = [
                MainBridgeTable(
                    main_bridge_id=bridge_id,
                    material_receiver_common_id=material_common_id,
                )
                for bridge_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Stump Bridge":
            materials = [
                StumpBridgeTable(
                    stump_bridge_id=stump_id,
                    material_receiver_common_id=material_common_id,
                )
                for stump_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Kapton Strips":
            materials = [
                KaptonStripsTable(
                    kapton_id=kapton_id,
                    material_receiver_common_id=material_common_id,
                )
                for kapton_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Glue":
            if len(form_data_dict["material_data"]["material_ids"]) != len(form_data_dict["material_data"]["expiry_dates"]):
                raise ValueError(
                    f"Glue: material_ids ({len(form_data_dict['material_data']['material_ids'])}) and "
                    f"expiry_dates ({len(form_data_dict['material_data']['expiry_dates'])}) count mismatch."
                )
            materials = [
                GlueTable(
                    glue_batch_id=glue_id,
                    expiry_date=datetime.datetime.strptime(
                        expiry_date, "%Y-%m-%d"
                    ).date(),
                    material_receiver_common_id=material_common_id,
                )
                for glue_id, expiry_date in zip(
                    form_data_dict["material_data"]["material_ids"],
                    form_data_dict["material_data"]["expiry_dates"],
                )
            ]

        elif form_data_dict["material_type"] == "Bond Wire":
            if len(form_data_dict["material_data"]["material_ids"]) != len(form_data_dict["material_data"]["expiry_dates"]):
                raise ValueError(
                    f"Bond Wire: material_ids ({len(form_data_dict['material_data']['material_ids'])}) and "
                    f"expiry_dates ({len(form_data_dict['material_data']['expiry_dates'])}) count mismatch."
                )
            materials = [
                BondWireTable(
                    expiry_date=datetime.datetime.strptime(
                        expiry_date, "%Y-%m-%d"
                    ).date(),
                    spool_id=spool_id,
                    material_receiver_common_id=material_common_id,
                )
                for spool_id, expiry_date in zip(
                    form_data_dict["material_data"]["material_ids"],
                    form_data_dict["material_data"]["expiry_dates"],
                )
            ]

        elif form_data_dict["material_type"] == "Wire Bonder Wedge Tool":
            materials = [
                WireBonderWedgeToolTable(
                    wedge_tool_id=wedge_tool_id,
                    material_receiver_common_id=material_common_id,
                )
                for wedge_tool_id in form_data_dict["material_data"]["material_ids"]
            ]

        else:
            print("Unknown material type")

        if materials:
            db.session.add_all(materials)
            db.session.commit()
            print("Materials added")
            from_id = materials[0].id
            to_id = materials[-1].id
            print(f"Form ID: {from_id}, To ID: {to_id}")
            save_elog_to_db(
                date_time_id=date_time_id,
                user_id=user_id,
                action="added",
                table_name=material_record.__tablename__,
                table_rows=material_record.id,
                remarks_material_receiver=f"{len(materials)} {form_data_dict['material_type']} {from_id} - {to_id}",
            )

    except Exception as e:
        db.session.rollback()
        raise e


def save_burnin_test_start_data(data_dict):
    """Insert the start-of-run BurninTestTable row and commit.

    Creates a BurninTestTable row with ``run_start_date_time_id``,
    ``run_start_user_id``, station, run number, run status, iteration
    plan and the five L + five R module placeholders, and commits it; the
    stop step later fills the ``run_stop_*`` fields on this same row (see
    :func:`save_burnin_test_stop_data`). No lineage propagation here: the
    referenced modules' ``used`` flags are not changed by burn-in.
    Finally appends an ElogTable entry whose action is the run status
    string. Commits itself; on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry
            ``run_start_date_time``, ``station_id``, ``run``,
            ``run_status``, ``iteration_plan``, ``module1L_id`` through
            ``module5L_id`` and ``module1R_id`` through ``module5R_id``,
            ``files``, ``comment``.

    Raises:
        ValueError: from ``save_datetime_to_db`` (missing/malformed
            ``run_start_date_time``).
        Exception: re-raised after ``db.session.rollback()`` on insertion
            or commit failure.
    """
    run_start_date_time_id = save_datetime_to_db(data_dict.get("run_start_date_time"))
    user_id = get_current_user_id()

    burnin_test_record = BurninTestTable(
        run_start_date_time_id=run_start_date_time_id,
        run_start_user_id=user_id,
        station_id=data_dict.get("station_id"),
        run=data_dict.get("run"),
        run_status=data_dict.get("run_status"),
        iteration_plan=data_dict.get("iteration_plan"),
        module1L_id=data_dict.get("module1L_id"),
        module2L_id=data_dict.get("module2L_id"),
        module3L_id=data_dict.get("module3L_id"),
        module4L_id=data_dict.get("module4L_id"),
        module5L_id=data_dict.get("module5L_id"),
        module1R_id=data_dict.get("module1R_id"),
        module2R_id=data_dict.get("module2R_id"),
        module3R_id=data_dict.get("module3R_id"),
        module4R_id=data_dict.get("module4R_id"),
        module5R_id=data_dict.get("module5R_id"),
        files=data_dict.get("files"),
        comment=data_dict.get("comment"),
    )
    try:
        db.session.add(burnin_test_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=run_start_date_time_id,
            user_id=user_id,
            action=data_dict.get("run_status"),
            table_name=BurninTestTable.__tablename__,
            table_rows=burnin_test_record.id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


def save_burnin_test_stop_data(data_dict):
    """
    Fill the stop-of-run fields on the BurninTestTable row created at start.

    Loads the run row by its PK — taken from ``data_dict["primary_id"]``
    (the earlier commit history called this key ``run_id``; the code and
    callers use ``primary_id``) — and, after saving a fresh DateTimeTable
    row for the stop time, sets ``run_stop_date_time_id``,
    ``run_stop_user_id``, cycle count, iteration list, module placement,
    the burn-in box / power supply / tracker / tracker-monitor ROOT file
    references, run status, files and comment, then commits. Appends an
    ElogTable entry with the run status string as action. Commits itself;
    on failure rolls back and re-raises.

    Args:
        data_dict: form data dict expected to carry ``primary_id`` (PK of
            the start row), ``run_stop_date_time``, ``cycle_count``,
            ``iteration_list``, ``module_placement``,
            ``burnin_box_root_file``, ``power_supply_root_file``,
            ``tracker_root_file``, ``tracker_monitor_root_file``,
            ``run_status``, ``files``, ``comment``.

    Raises:
        ValueError: from ``save_datetime_to_db`` (missing/malformed
            ``run_stop_date_time``), or when no row with the given
            ``primary_id`` exists.
        Exception: re-raised after ``db.session.rollback()`` on commit
            failure.
    """
    # the supplied datetime and get the current user id
    run_stop_date_time_id = save_datetime_to_db(data_dict.get("run_stop_date_time"))
    user_id = get_current_user_id()

    # Get the primary‑key of the row we want to update.
    # NOTE: do NOT put a trailing comma – that would make it a tuple.
    primary_id = data_dict.get("primary_id")

    # Load the existing record from the DB.
    burnin_test_record = db.session.get(BurninTestTable, primary_id)
    if not burnin_test_record:
        # If the id is wrong we cannot update; raise or handle as you like.
        raise ValueError(f"BurninTestTable record with id={primary_id} not found")

    # Update the fields that belong to the *stop* step.
    burnin_test_record.run_stop_date_time_id = run_stop_date_time_id
    burnin_test_record.run_stop_user_id = user_id
    burnin_test_record.cycle_count = data_dict.get("cycle_count")
    burnin_test_record.iteration_list = data_dict.get("iteration_list")
    burnin_test_record.module_placement = data_dict.get("module_placement")
    burnin_test_record.burnin_box_root_file = data_dict.get("burnin_box_root_file")
    burnin_test_record.power_supply_root_file = data_dict.get("power_supply_root_file")
    burnin_test_record.tracker_root_file = data_dict.get("tracker_root_file")
    burnin_test_record.tracker_monitor_root_file = data_dict.get(
        "tracker_monitor_root_file"
    )
    burnin_test_record.run_status = data_dict.get("run_status")
    burnin_test_record.files = data_dict.get("files")
    burnin_test_record.comment = data_dict.get("comment")

    try:
        # Commit – the object is already Attached in the session,
        # so just commit the changes.
        db.session.commit()

        # Log the action (use the same id we just updated)
        save_elog_to_db(
            date_time_id=run_stop_date_time_id,
            user_id=user_id,
            action=data_dict.get("run_status"),
            table_name=BurninTestTable.__tablename__,
            table_rows=primary_id,
        )
    except Exception as e:
        db.session.rollback()
        raise e


#PotatoTable functions
# ---- module-level: only static config stays here ----
DATA_DIRS = ["/potatodata/Grader", "/potatodata/NotUploading/Grader"]

# Potato root-file lookup dirs (tests override these; see setup.sh exports).
POTATO_TEST_OUTPUT_DIR = os.environ.get("TEST_OUTPUT_FILES_DIR", "/potatodata/TestOutput")
POTATO_DROPBOX_DIR = os.environ.get("DROPBOX_FILES_DIR", "/potatodata/Dropbox")
POTATO_NEED_REVIEW_DIR = os.environ.get("NEED_REVIEW_FILES_DIR", "/potatodata/NeedReview")

# Process-lifetime mutable module state (rebuilt by refresh_lookup_tables(),
# never persisted; AGENTS.md 8.6 warns against parallel access):
#   parsed_data - list of dicts parsed from file NAMES in DATA_DIRS
#   PARSED_LOOKUP - {(module_name, working_datetime) -> index into parsed_data}
#   NOISE_LOOKUP - {parsed_data index -> NoiseTestGiphtTable.id} for +-300s matches
#   BURNIN_LOOKUP - {parsed_data index -> BurninTestTable.id} for within-run-span matches
parsed_data = []
PARSED_LOOKUP = {}
NOISE_LOOKUP = {}
BURNIN_LOOKUP = {}

def _parse_ts(s: str) -> Optional[int]:
    """Parse a datetime string to a unix timestamp, or None if unparseable.

    Tries ``%Y-%m-%d %H:%M:%S.%f`` then ``%Y-%m-%d %H:%M:%S``. Used only by
    :func:`burnin_test_diff_array` to parse burn-in run start/stop strings.

    Args:
        s: datetime string in one of the two accepted formats.

    Returns:
        int: integer unix timestamp, or None when ``s`` is None or matches
            neither format.
    """
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return int(datetime.datetime.strptime(s, fmt).timestamp())
        except (ValueError, TypeError):
            pass
    return None


def noise_test_diff_array(parsed_data, U):
    """Match parsed grader files to noise-test rows by module and time.

    Pairs each noise-test row ``U`` with each parsed-file dict when the
    module name matches exactly and the parsed file's ``working_datetime``
    is within a hard-coded plus-or-minus 300-second (5-minute) window of
    the noise test's. Note the returned pair orientation: the first
    element indexes ``U`` (noise test), the second indexes
    ``parsed_data``; the caller (:func:`refresh_lookup_tables`) reads it
    that way. Compute is O(len(U) * len(parsed_data)).

    Args:
        parsed_data: list of dicts parsed from grader file names and XML
            (keys ``working_datetime`` as datetime, ``module_name``).
        U: rows from ``viewer_tools.get_noise_test()``; each carries a
            ``working_datetime`` string (``YYYY-MM-DD HH:MM``) and
            ``module_id`` module name.

    Returns:
        list[tuple[int, int]]: ``(noise_test_index, parsed_file_index)``
        pairs, possibly multiple matches per parsed file.
    """
    U1 = [int(datetime.datetime.strptime(k.get("working_datetime"), "%Y-%m-%d %H:%M").timestamp()) for k in U]
    U2 = [k.get("module_id") for k in U]
    W1 = [int(p.get("working_datetime").timestamp()) for p in parsed_data]
    W2 = [p.get("module_name") for p in parsed_data]

    return [(i, j) for i, u in enumerate(U1) for j, w in enumerate(W1) if abs(w - u) <= 300 and U2[i] == W2[j]]


def burnin_test_diff_array(parsed_data, V):
    """Match parsed grader files to burn-in runs by module and time span.

    Pairs each burn-in run ``V`` with each parsed-file dict when the
    parsed file's ``working_datetime`` falls within the run's
    start-to-stop window (both endpoints parsed by :func:`_parse_ts`;
    rows with unparseable timestamps are skipped) and the parsed file's
    ``module_name`` appears among the run's ten module id slots (``1L``
    through ``5L`` and ``1R`` through ``5R``). Returned pair orientation:
    the first element indexes ``V`` (burn-in run), the second indexes
    ``parsed_data``; the caller reads it that way. Compute is
    O(len(V) * len(parsed_data)).

    Args:
        parsed_data: list of dicts parsed from grader file names and XML
            (keys ``working_datetime`` as datetime, ``module_name``).
        V: rows from ``viewer_tools.get_burnin_test_data()``; each carries
            ``run_start_date_time``/``run_stop_date_time`` strings and the
            ``module<i>L/R>_id`` module names.

    Returns:
        list[tuple[int, int]]: ``(burnin_run_index, parsed_file_index)``
        pairs, possibly multiple matches per parsed file.
    """
    W1 = [int(p.get("working_datetime").timestamp()) for p in parsed_data]
    W2 = [p.get("module_name") for p in parsed_data]
    matches = []
    for i, row in enumerate(V):
        start = _parse_ts(row.get("run_start_date_time"))
        stop = _parse_ts(row.get("run_stop_date_time"))
        if start is None or stop is None:
            continue

        modules = [
            row.get("module1L_id"),
            row.get("module2L_id"),
            row.get("module3L_id"),
            row.get("module4L_id"),
            row.get("module5L_id"),
            row.get("module1R_id"),
            row.get("module2R_id"),
            row.get("module3R_id"),
            row.get("module4R_id"),
            row.get("module5R_id"),
        ]
        for j, t in enumerate(W1):
            if start <= t <= stop and W2[j] in modules:
                matches.append((i, j))
    return matches

def _potato_xml_files():
    """Collect every grader ``*.xml`` under ``DATA_DIRS``, sorted per dir.

    The single directory scan shared by :func:`refresh_lookup_tables` and
    :func:`import_potato_data`, so one import run does not glob the tree
    twice.

    Returns:
        list[pathlib.Path]: files in ``DATA_DIRS`` order, name-sorted
        within each directory.
    """
    files = []
    for data_dir in DATA_DIRS:
        found = sorted(Path(data_dir).glob("*.xml"))
        print(f"{data_dir}: found {len(found)} XML files")
        files.extend(found)
    return files

def refresh_lookup_tables(files=None, filename_rows=None):
    """
    Rebuild parsed_data / PARSED_LOOKUP / NOISE_LOOKUP / BURNIN_LOOKUP from
    the current state of the filesystem and DB. Must be called at the start
    of every import run (and anywhere else that relies on fresh matches)
    so stale, process-lifetime-scoped snapshots can't cause silently-missed
    workflow_table/workflow_row matches.

    Parses file NAMES only (full XML parsing happens later per file in
    ``extract_data_from_file``). Reads current NoiseTestGiphtTable and
    BurninTestTable state through raw-sqlite helpers
    ``viewer_tools.get_noise_test`` / ``get_burnin_test_data``, matches
    them with :func:`noise_test_diff_array` (time window plus-or-minus
    300 s) and :func:`burnin_test_diff_array` (run start-to-stop span),
    then swaps all four module globals at once so readers never observe
    a half-rebuilt state. No DB writes; the new NOISE_LOOKUP maps parsed
    file index to NoiseTestGiphtTable id, BURNIN_LOOKUP to BurninTestTable
    id (later match wins if a file matches several runs).

    Args:
        files: optional pre-collected list of grader ``*.xml`` paths. When
            None, ``DATA_DIRS`` is scanned via :func:`_potato_xml_files`;
            :func:`import_potato_data` passes the list it is about to parse
            so the tree is globbed only once per run.
        filename_rows: optional :func:`extract_data_from_file_name` results
            parallel to ``files``. :func:`import_potato_data` passes the
            rows it parsed so each file name is split only once per run;
            they become ``parsed_data`` as-is, so callers must not mutate
            them afterwards.

    Returns:
        dict: ``{"no_of_parsed_files", "no_of_noise_matches",
        "no_of_burnin_matches"}`` counts.
    """
    global parsed_data, PARSED_LOOKUP, NOISE_LOOKUP, BURNIN_LOOKUP

    if filename_rows is None:
        if files is None:
            files = _potato_xml_files()
        filename_rows = [extract_data_from_file_name(file) for file in files]

    new_parsed_data = filename_rows
    new_parsed_lookup = {}
    for index, p in enumerate(new_parsed_data):
        new_parsed_lookup[(p["module_name"], p["working_datetime"])] = index

    V = get_burnin_test_data()
    U = get_noise_test()

    M = noise_test_diff_array(new_parsed_data, U)
    B = burnin_test_diff_array(new_parsed_data, V)

    new_noise_lookup = {j: U[i].get("test_id") for i, j in M}
    new_burnin_lookup = {j: V[i].get("primary_id") for i, j in B}

    # atomic-ish swap: readers never see a half-built set of structures
    parsed_data = new_parsed_data
    PARSED_LOOKUP = new_parsed_lookup
    NOISE_LOOKUP = new_noise_lookup
    BURNIN_LOOKUP = new_burnin_lookup

    return {
        "no_of_parsed_files": len(parsed_data),
        "no_of_noise_matches": len(NOISE_LOOKUP),
        "no_of_burnin_matches": len(BURNIN_LOOKUP),
    }

def extract_data_from_file_name(filename: str):
    """Parse a single grader XML file's NAME into a PotatoTable-shaped dict.

    Expected file-name layout (underscore-separated): first 4 tokens are
    the module name, then ``YYYY-MM-DD``, ``HhMmSs`` timestamp parsed as
    ``%Y-%m-%d_%Hh%MmSs``, temperature token with a stripped unit suffix
    (e.g. ``"-15C"`` becomes -15), test type, ph2acf version, analysis
    token (index 9 is skipped), analysis version, grade (index 11) and
    grader version (index 12). Missing ``run_type`` / ``problem_type`` /
    ``comment`` / ``workflow_table`` / ``workflow_row`` default to
    None, ``dca_upload_flag`` to False, ``status`` to "" and ``valid`` to
    True — the deeper values come from :func:`extract_data_from_file`.
    No DB access and no file read: the name alone is metadata.

    Args:
        filename: path or name of the grader XML file; only the stem is
            used.

    Returns:
        dict with keys matching PotatoTable columns.

    Raises:
        ValueError: if the timestamp segment is malformed or the name has
            fewer than 13 underscore-separated tokens.
    """
    name = Path(filename).stem
    parts = name.split("_")
    parsed_data= {
        "module_name": "_".join(parts[:4]),
        "working_datetime": datetime.datetime.strptime(
            f"{parts[4]}_{parts[5]}",
            "%Y-%m-%d_%Hh%Mm%Ss",
        ),
        "temperature": int(parts[6][:-1]),
        "test_type": parts[7],
        "ph2acf_version": parts[8],
        "run_type": None,
        "analysis_version": parts[10],
        "valid": True,
        "status": "",
        "comment": None,
        "problem_type": None,
        "dca_upload_flag": False,
        "workflow_table": None,
        "workflow_row": None,
        "grade": parts[11],
        "grader_version": parts[12]
    }
    return parsed_data

def _potato_xml_body(filename, grade):
    """Read the two body-derived fields of a grader XML file.

    Only ``problem_type`` and ``run_type`` come from the file contents;
    every other PotatoTable column is derived from the file name or from
    the companion ``.root`` files, so only these two are worth caching
    (see :func:`_read_potato_parse_cache`).

    Args:
        filename: path of the grader XML file.
        grade: grade token of the file name, already parsed by
            :func:`extract_data_from_file_name`; grade ``"A"`` files
            carry no problem type.

    Returns:
        dict: ``{"problem_type": ..., "run_type": ...}``; problem_type is
        None for grade ``"A"`` and for files with fewer than two ``TYPE``
        elements.

    Raises:
        Exception: whatever ``xml.etree.ElementTree`` raises for a
            missing or malformed XML file (e.g. FileNotFoundError,
            SyntaxError/ParseError).
    """
    root = ET.parse(filename).getroot()
    problem_type = None
    if grade != "A":
        types = root.findall(".//TYPE")
        if len(types) >= 2:
            problem_type = types[1].text.strip()
    run = root.find(".//RUN_TYPE")
    return {"problem_type": problem_type, "run_type": run.text.strip()}


def _potato_dca_upload_flag(filepath):
    """Decide a grader XML file's DCA upload flag from its path alone.

    Recomputed on every import and never cached: a companion ``.root``
    can appear later under an unchanged XML path, which flips the flag.

    Args:
        filepath: path of the grader XML file.

    Returns:
        bool | None: False when the path contains ``NotUploading``; True
        when the ``<stem-before-"_ANALYSIS">.root`` companion exists under
        ``POTATO_TEST_OUTPUT_DIR``; None otherwise (no ``"_ANALYSIS"``
        marker, or no companion in the test-output directory).
    """
    filepath = Path(filepath)
    if "NotUploading" in str(filepath):
        return False
    stem = filepath.stem
    analysis_pos = stem.find("_ANALYSIS")
    if analysis_pos == -1:
        return None
    root_file = stem[:analysis_pos] + ".root"
    if (Path(POTATO_TEST_OUTPUT_DIR) / root_file).exists():
        return True
    return None


def extract_data_from_file(filename, body=None, filename_data=None):
    """Parse a grader XML file (name and contents) into a PotatoTable dict.

    Starts from ``filename_data`` or :func:`extract_data_from_file_name`,
    then fills the body-derived fields from ``body`` or, when it is None,
    by parsing the XML via :func:`_potato_xml_body`; the DCA upload flag
    always comes from the path via :func:`_potato_dca_upload_flag`. Files
    are only read, never written.

    Args:
        filename: path of the grader XML file.
        body: optional :func:`_potato_xml_body` result for this path, from
            the parse cache; when None the file is parsed.
        filename_data: optional :func:`extract_data_from_file_name` result
            for this path that the caller already computed (the lookup
            tables hold one per file); it is copied, never mutated.

    Returns:
        dict: the file-name dict updated with ``problem_type``,
            ``dca_upload_flag`` and ``run_type``.

    Raises:
        Exception: whatever ``xml.etree.ElementTree`` raises for a
            missing or malformed XML file (e.g. FileNotFoundError,
            SyntaxError/ParseError).
    """
    if filename_data is None:
        filename_data = extract_data_from_file_name(filename)
    parsed_data = dict(filename_data)
    if body is None:
        body = _potato_xml_body(filename, parsed_data["grade"])
    parsed_data["problem_type"] = body["problem_type"]
    parsed_data["dca_upload_flag"] = _potato_dca_upload_flag(filename)
    parsed_data["run_type"] = body["run_type"]
    return parsed_data

def file_from_which_test(filename, body=None, filename_data=None):
    """Determine which workflow a grader XML file belongs to.

    Parses the file (:func:`extract_data_from_file`), forces ``comment``
    to None, and looks the file up in the module-global
    ``PARSED_LOOKUP`` by (module name, working datetime) — so
    :func:`refresh_lookup_tables` must have run in this process first
    (``import_potato_data`` does so). Noise matches win: if the parsed
    index is in ``NOISE_LOOKUP`` the result gets ``workflow_table =
    "NoiseTestGiphtTable"`` with ``workflow_row`` set to the matching
    NoiseTestGiphtTable id; else a burn-in match sets
    ``"BurninTestTable"`` with the BurninTestTable id; a known file with
    neither match, or an unknown file, ends with both fields None.

    Args:
        filename: path of the grader XML file.
        body: optional cached :func:`_potato_xml_body` result for this
            path, forwarded to :func:`extract_data_from_file` so a cache
            hit never opens the XML.
        filename_data: optional :func:`extract_data_from_file_name`
            result for this path, forwarded to
            :func:`extract_data_from_file` so the name is not split twice
            per run.

    Returns:
        dict: PotatoTable-shaped dict with ``workflow_table`` and
        ``workflow_row`` filled in (or None).
    """
    parsed = extract_data_from_file(filename, body=body, filename_data=filename_data)
    parsed["comment"]= None #str(f"imported at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    j = PARSED_LOOKUP.get((parsed["module_name"], parsed["working_datetime"]))

    if j is None:
        return parsed

    noise_id = NOISE_LOOKUP.get(j)
    if noise_id is not None:
        parsed["workflow_table"] = NoiseTestGiphtTable.__tablename__
        parsed["workflow_row"] = noise_id
        return parsed

    elif j in BURNIN_LOOKUP:
        parsed["workflow_table"] = "BurninTestTable"
        parsed["workflow_row"] = BURNIN_LOOKUP[j]
        return parsed


    parsed["workflow_table"] = None
    parsed["workflow_row"] = None

    return parsed


# Potato import batching and duplicate detection.
# One executemany INSERT per chunk replaces one commit per file: a committed
# row costs a journal fsync (~10 ms on the deployment disk), a batched row
# ~0.02 ms, so writes stop being the bottleneck of an import.
POTATO_IMPORT_CHUNK_SIZE = 500

# PotatoTable columns compared by the duplicate check: every key
# ``extract_data_from_file_name`` produces except ``comment``, which the
# previous per-row check dropped before querying.
POTATO_KEY_COLUMNS = (
    "module_name",
    "working_datetime",
    "temperature",
    "test_type",
    "ph2acf_version",
    "run_type",
    "analysis_version",
    "valid",
    "status",
    "problem_type",
    "dca_upload_flag",
    "workflow_table",
    "workflow_row",
    "grade",
    "grader_version",
)


def _potato_key(parsed_data):
    """Return the duplicate-detection key of one parsed potato dict.

    Args:
        parsed_data: PotatoTable-shaped dict from
            :func:`file_from_which_test`.

    Returns:
        tuple: values of ``POTATO_KEY_COLUMNS``, in that order.
    """
    return tuple(parsed_data[column] for column in POTATO_KEY_COLUMNS)


def _existing_potato_keys():
    """Return every PotatoTable duplicate-detection key already stored.

    Replaces one 15-column ``filter_by`` probe per imported file with a
    single projection of all keys (one round trip). Read-only.

    Returns:
        set[tuple]: keys in ``POTATO_KEY_COLUMNS`` order, one per stored
        row.
    """
    columns = [getattr(PotatoTable, name) for name in POTATO_KEY_COLUMNS]
    return {tuple(row) for row in db.session.query(*columns).all()}


def _insert_potato_rows(pending, summary):
    """Insert queued ``(path, parsed_data)`` pairs in chunked commits.

    Rows are written ``POTATO_IMPORT_CHUNK_SIZE`` per transaction, in queue
    order. A failed chunk is rolled back and all of its files are recorded
    in ``summary["failed_files"]``; later chunks still run. A path enters
    ``summary["new_files"]`` only after its chunk commits.

    Args:
        pending: list of ``(path, parsed_data)`` pairs to insert.
        summary: import summary dict, updated in place.

    Returns:
        int: number of rows inserted.
    """
    inserted = 0
    for start in range(0, len(pending), POTATO_IMPORT_CHUNK_SIZE):
        chunk = pending[start:start + POTATO_IMPORT_CHUNK_SIZE]
        try:
            db.session.execute(
                PotatoTable.__table__.insert(),
                [parsed_data for _, parsed_data in chunk],
            )
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"ERROR inserting {len(chunk)} potato rows: {e}")
            summary["failed_files"].extend(str(path) for path, _ in chunk)
            continue
        inserted += len(chunk)
        summary["new_files"].extend(str(path) for path, _ in chunk)
    return inserted


# File-based lock guarding import_potato_data.
# The Flask app runs under a WSGI server with multiple worker PROCESSES,
# We use an advisory flock on a lock file in /tmp,
# which works across all worker processes. flock is released automatically
# if a process dies, so a crashed worker can never leave a stale lock.
# NOTE: fcntl.flock is POSIX-only (fine for the Linux WSGI server).

UID = os.getuid()
LOCK_FILE_PATH = f"/tmp/import-potato-lock-{UID}.json"


def _read_lock_info():
    """Peek at the lock file to report who is currently running the import.

    Reads ``LOCK_FILE_PATH`` (``/tmp/import-potato-lock-<UID>.json``); on
    any read or JSON error returns ``{"user": None, "start_time": None}``
    so callers can fall back to "another user". No locking is done here —
    the reader does not need the flock.

    Returns:
        dict: ``{"user": username-or-None, "start_time": unix ts or
        None}``.
    """
    try:
        with open(LOCK_FILE_PATH, "r") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"user": None, "start_time": None}


def _write_lock_info(lock_fd, user, start_time):
    """Rewrite the lock file with current holder info (caller must hold the flock).

    Truncates ``LOCK_FILE_PATH`` and writes a JSON body
    ``{"user": ..., "start_time": ...}`` through the already-open
    descriptor; the caller must own the ``fcntl.flock`` on it. Used to
    record who started an import and to clear the record (None, None) on
    release.

    Args:
        lock_fd: open, writable file descriptor of the lock file.
        user: username to record, or None when clearing.
        start_time: unix timestamp of acquisition, or None when clearing.
    """
    os.ftruncate(lock_fd, 0)
    os.lseek(lock_fd, 0, os.SEEK_SET)
    os.write(lock_fd, json.dumps({"user": user, "start_time": start_time}).encode())


# Parse cache for the body-derived fields of grader XML files.
# An unchanged path always names the same grader XML, so its
# ``problem_type`` / ``run_type`` can be reused instead of re-parsing
# ``.//TYPE`` and ``.//RUN_TYPE``. Deleted or moved files drop out on their
# own: every run rebuilds the map from the files it actually scanned and
# rewrites the cache only when the map changed.
POTATO_PARSE_CACHE_PATH = Path(f"/tmp/potato-parse-cache-{UID}.json")
POTATO_PARSE_CACHE_VERSION = 1

# Process-lifetime copy of the cache file: loaded on the first import in this
# process, then replaced after every import, so repeat runs skip the JSON load.
# A Flask restart drops it and the next import reads the file again.
_POTATO_PARSE_CACHE = None


def _read_potato_parse_cache():
    """Return the cached XML-body fields keyed by absolute file path.

    A missing, unreadable or corrupt cache file, and any payload written
    by another ``POTATO_PARSE_CACHE_VERSION``, all read as an empty cache,
    so a bad file only costs one re-parse.

    Returns:
        dict: ``{absolute_path: {"problem_type": ..., "run_type": ...}}``.
    """
    try:
        with open(POTATO_PARSE_CACHE_PATH, "r") as f:
            payload = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    if payload.get("version") != POTATO_PARSE_CACHE_VERSION:
        return {}
    files = payload.get("files")
    return files if isinstance(files, dict) else {}


def _get_potato_parse_cache(force=False):
    """Return the process-lifetime parse cache, loading it from disk once.

    The file is read on the first import of a Flask process and the map is
    kept in memory afterwards, so repeat imports skip the JSON load. The
    returned dict is the live global: callers read it but never mutate it,
    and hand it back through :func:`_store_potato_parse_cache` when they
    have built this run's map.

    Args:
        force: ignore both the in-memory map and the file and return an
            empty cache, so every scanned file is parsed again.

    Returns:
        dict: ``{absolute_path: {"problem_type": ..., "run_type": ...}}``.
    """
    global _POTATO_PARSE_CACHE
    if force:
        return {}
    if _POTATO_PARSE_CACHE is None:
        _POTATO_PARSE_CACHE = _read_potato_parse_cache()
    return _POTATO_PARSE_CACHE


def _write_potato_parse_cache(files):
    """Replace the parse cache with ``files``, atomically and silently.

    Writes a pid-suffixed sibling and renames it over the cache, so a
    concurrent reader never sees a half-written map. Any write error is
    reported and swallowed: the cache is an optimisation, an import must
    not fail because ``/tmp`` is full.

    Args:
        files: dict of ``{absolute_path: {"problem_type", "run_type"}}``.
    """
    payload = {"version": POTATO_PARSE_CACHE_VERSION, "files": files}
    tmp_path = Path(f"{POTATO_PARSE_CACHE_PATH}.{os.getpid()}.tmp")
    try:
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, POTATO_PARSE_CACHE_PATH)
    except OSError as e:
        print(f"WARNING: could not write potato parse cache: {e}")


def _store_potato_parse_cache(files):
    """Adopt ``files`` as the process-lifetime parse cache.

    Only the in-memory map changes here: the caller decides whether the
    file on disk needs rewriting, which it does by comparing ``files``
    with the map :func:`_get_potato_parse_cache` returned.

    Args:
        files: dict of ``{absolute_path: {"problem_type", "run_type"}}``
            built from the files this run scanned.
    """
    global _POTATO_PARSE_CACHE
    _POTATO_PARSE_CACHE = files


def import_potato_data(force=False):
    """Import every not-yet-imported grader XML file into PotatoTable.

    Runs inside the Flask app context (imported locally to avoid import
    cycles) and is serialised across WSGI worker processes with a
    non-blocking ``fcntl.flock`` on ``LOCK_FILE_PATH``; if another worker
    holds the lock, flashes an info message naming the current holder and
    returns None. Steps: scan ``DATA_DIRS`` once
    (:func:`_potato_xml_files`), parse every file name once
    (:func:`extract_data_from_file_name`) and hand both lists to
    :func:`refresh_lookup_tables`; parse and match every file serially via
    :func:`file_from_which_test`, reusing the parsed name and
    ``problem_type`` / ``run_type`` from the parse cache
    (:func:`_get_potato_parse_cache`, read from disk once per process) for
    paths that were parsed before; take one duplicate-key snapshot with
    :func:`_existing_potato_keys` and skip files already in it (and repeats
    within the same run); insert the rest in
    ``POTATO_IMPORT_CHUNK_SIZE``-row ``executemany`` chunks via
    :func:`_insert_potato_rows`. Per-file parse failures and per-chunk
    insert failures are caught, logged and counted, not fatal. The lock
    record is cleared and the lock released in a ``finally`` block
    regardless of outcome. No elog entry is written for imports.

    Args:
        force: bypass the parse cache, parsing every scanned file again;
            the cache is then rebuilt from this run. Set by
            ``/full_reset_potato_table?force=1``.

    Returns:
        dict: summary with file lists (``existing_files``, ``new_files``,
        ``failed_files``), counts, ``no_of_total_files`` and wall-clock
        ``time_taken`` seconds; None when another worker holds the lock.
    """
    user = get_current_username()
    from app import app
    with app.app_context():
        # Open (or create) the lock file shared by all WSGI worker processes.
        lock_fd = os.open(LOCK_FILE_PATH, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            # Try to acquire the cross-process lock without waiting: if another
            # worker process is already running this import, flash and return.
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                holder = _read_lock_info()
                holder_user = holder.get("user") or "another user"
                holder_start = holder.get("start_time")
                holder_start_str = (
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(holder_start))
                    if holder_start
                    else "unknown time"
                )
                flash(f"Potato refresh is currently in progress by user {holder_user}, started at {holder_start_str}", "info")
                return None

            # Lock acquired: record who started the import and when
            start_time = time.time()
            _write_lock_info(lock_fd, user, start_time)

            try:
                files = _potato_xml_files()
                filename_rows = [extract_data_from_file_name(file) for file in files]
                refresh_summary = refresh_lookup_tables(files, filename_rows)
                print(f"Refreshed lookups: {refresh_summary}")

                potato_import_summary = {"existing_files": [], "new_files": [], "failed_files": [], "no_of_existing_files": 0, "no_of_new_files": 0, "no_of_failed_files": 0, "no_of_total_files": 0, "time_taken": 0}
                total_files = len(files)

                parse_start = time.time()
                cache = _get_potato_parse_cache(force)
                known_keys = _existing_potato_keys()
                pending = []
                parsed_bodies = {}
                parsed_files = 0
                cached_files = 0
                for file, filename_data in zip(files, filename_rows):
                    cache_key = os.path.abspath(str(file))
                    body = cache.get(cache_key)
                    try:
                        parsed_data = file_from_which_test(
                            file, body=body, filename_data=filename_data
                        )
                    except Exception as e:
                        print(f"ERROR processing: {file}")
                        print(f"Reason: {e}")
                        potato_import_summary["failed_files"].append(str(file))
                        continue

                    parsed_bodies[cache_key] = {
                        "problem_type": parsed_data["problem_type"],
                        "run_type": parsed_data["run_type"],
                    }
                    if body is None:
                        parsed_files += 1
                    else:
                        cached_files += 1

                    key = _potato_key(parsed_data)
                    if key in known_keys:
                        potato_import_summary["existing_files"].append(str(file))
                        continue

                    known_keys.add(key)
                    pending.append((file, parsed_data))
                if parsed_bodies != cache:
                    _write_potato_parse_cache(parsed_bodies)
                _store_potato_parse_cache(parsed_bodies)
                parse_seconds = time.time() - parse_start

                insert_start = time.time()
                inserted = _insert_potato_rows(pending, potato_import_summary)
                insert_seconds = time.time() - insert_start

                existing = len(potato_import_summary["existing_files"])
                failed = len(potato_import_summary["failed_files"])

                potato_import_summary["no_of_existing_files"] = existing
                potato_import_summary["no_of_new_files"] = len(potato_import_summary["new_files"])
                potato_import_summary["no_of_failed_files"] = failed

                potato_import_summary["no_of_total_files"] = existing + potato_import_summary["no_of_new_files"] + failed

                end_time = time.time()
                potato_import_summary["time_taken"] = end_time - start_time

                print("========== IMPORT SUMMARY ==========")
                print(f"Total XML files found : {total_files}")
                print(f"Inserted             : {inserted}")
                print(f"Already existing     : {existing}")
                print(f"Failed               : {failed}")
                print(f"Parsed from XML      : {parsed_files}")
                print(f"Reused from cache    : {cached_files}")
                print(f"Parse time           : {parse_seconds:.1f} s")
                print(f"Insert time          : {insert_seconds:.1f} s")
                print(f"Time taken           : {potato_import_summary['time_taken']:.1f} s")
                print("====================================")
                return potato_import_summary
            finally:
                # Always release the lock, even if an exception occurred
                _write_lock_info(lock_fd, None, None)
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


def get_potato_data():
    """Return all PotatoTable rows, including invalid ones.

    A plain, unsorted ``query.all()`` with no validity, DCA-flag or
    workflow filtering — callers filter as needed. Read-only: no session
    writes or commits.

    Returns:
        list: every PotatoTable row currently in the DB.
    """
    return PotatoTable.query.all()
