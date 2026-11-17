"""Read-model query helpers backing the dropdown/choice lists on the
tracker's data-entry and resource-endpoint pages.

The functions here never write to the database; they only issue ``SELECT``
queries through ``db.session`` (the caller owns commit boundaries, but
these helpers never open a transaction themselves). Tuples returned by
the fetchers follow the WTForms ``choices`` convention ``(value, label)``
and, by default, are prefixed with a blank ``("", "---")`` option
(:data:`DEFAULT_EMPTY_OPTION`) so forms start empty.
"""

from typing import Any, Dict, List, Tuple, Optional
from sqlalchemy import inspect
from sqlalchemy.orm import aliased
from database_tables import db


DEFAULT_EMPTY_OPTION = [("", "---")]


# =========================================================
# SORT HELPERS
# =========================================================

def sort_alphabetically(data):
    """Sort choice tuples alphabetically by their label (second element)."""

    return sorted(data, key=lambda x: str(x[1]).lower())


def filter_tuple_list(tuple_list, filter_value):
    """Filter choice tuples to those whose label contains a substring.

    Case-insensitive containment test on the label (second element); the
    placeholder entry with an empty value is always kept so forms retain
    their blank option.

    Args:
        tuple_list: ``[(value, label), ...]`` tuples, typically the
            output of :func:`fetch_tuples`.
        filter_value: Substring to look for in labels, lowercased before
            comparison.

    Returns:
        Filtered list; the ``("", "---")`` empty option is preserved.
    """

    return [(x, y) for x, y in tuple_list if x == "" or filter_value in y.lower()]

# requires only module_name
def sort_list_by_module_number(modules):
    """Sort a list of module names by their trailing number, newest first.

    Keys on the integer after the last ``-`` of each string (e.g. the
    ``04`` of ``M2S1L-04``); strings without a numeric suffix sort as
    ``-1`` and therefore sink to the end. ``app.py`` uses this for the
    module-name dropdown lists.

    Args:
        modules: List of module name strings.

    Returns:
        New list sorted descending by module number.
    """

    return sorted(
        modules,
        key=lambda x: (int(x.split("-")[-1]) if x.split("-")[-1].isdigit() else -1),
        reverse=True,
    )


def sort_by_module_number(data):
    """Sort choice tuples by the trailing number of their labels, newest first.

    Same ordering as :func:`sort_list_by_module_number` but for
    ``(value, label)`` tuples: keys on the integer after the last ``-``
    of the label; labels without a numeric suffix sort as ``-1``.

    Args:
        data: ``[(value, label), ...]`` tuples.

    Returns:
        New list sorted descending by the label's module number.
    """
    return sorted(
        data,
        key=lambda x: (
            int(str(x[1]).split("-")[-1])
            if str(x[1]).split("-")[-1].isdigit()
            else -1
        ),
        reverse=True,
    )


# =========================================================
# FILTER BUILDER
# =========================================================

def build_filters(model, filters: Optional[Dict] = None):
    """Build a list of SQLAlchemy conditions from a dict-style filter spec.

    Supported operators:

    field=value (equality, default when no ``__`` suffix)
    field__ne=value (not equal; rows where the column is NULL also match)
    field__in=[...]
    field__like="%abc%"
    field__gte=value
    field__lte=value
    field__contains="abc"
    field__not_in=[...] (NULL rows also match)

    Keys naming columns the model does not have, and unknown operators,
    are silently skipped (the filter is dropped, not an error). All
    conditions are ANDed by the caller via ``query.filter(*conditions)``.

    Args:
        model: SQLAlchemy model class the conditions are built against;
            may also be an ``aliased()`` of one (used with
            :func:`fetch_foreign_key_tuples`).
        filters: Mapping of ``field`` or ``field__operator`` keys to
            comparison values; ``None`` or empty yields ``[]``.

    Returns:
        List of SQLAlchemy binary expressions, possibly empty.
    """

    if not filters:
        return []

    conditions = []

    operator_map = {
        # include NULL values for "ne", "not_in" operators
        "ne": lambda c, v: (c != v) | (c.is_(None)),
        "eq": lambda c, v: c == v,
        "in": lambda c, v: c.in_(v),
        "like": lambda c, v: c.like(v),
        "gte": lambda c, v: c >= v,
        "lte": lambda c, v: c <= v,
        "contains": lambda c, v: c.contains(v),
        "not_in": lambda c, v: ~(c.in_(v)) | (c.is_(None)),
    }

    for key, value in filters.items():

        if "__" in key:
            field_name, operator = key.split("__", 1)
        else:
            field_name, operator = key, "eq"

        if not hasattr(model, field_name):
            continue

        column = getattr(model, field_name)

        if operator in operator_map:
            conditions.append(operator_map[operator](column, value))

    return conditions


# =========================================================
# CORE QUERY
# =========================================================

def fetch_tuples(
    model,
    *fields,
    filters=None,
    sort=True,
    include_empty=True,
    sorter=sort_alphabetically,
):
    """
    Generic tuple fetcher: primary key plus requested fields as a sorted
    list of ``(value, label)`` choice tuples.

    Preconditions: called within an active Flask application context /
    ``db.session``; read-only (never commits or writes).

    Args:
        model: SQLAlchemy model class to query.
        *fields: Names of columns to select; the first primary key column
            is always prepended. Unknown names raise ``ValueError``.
        filters: Optional :func:`build_filters`-style filter dict.
        sort: Sort the result list (post-query, in Python) before
            prefixing the empty option.
        include_empty: When True (default), prefix the list with the
            ``("", "---")`` placeholder so the result can be assigned
            straight to a WTForms ``choices`` attribute.
        sorter: Sort key callable applied to the tuple list; defaults to
            :func:`sort_alphabetically` (by label, case-insensitive).

    Returns:
        ``[(primary_key_value, field1_value, ...), ...]``; the empty
        option tuple is ``("", "---")``. Rows load via
        ``query.all()``, so the session is left clean (no write).

    Raises:
        ValueError: when a requested field name does not exist on the
            model.
    """

    mapper = inspect(model)
    primary_key = mapper.primary_key[0].name

    query_fields = [
        getattr(model, primary_key)
    ]

    for field in fields:
        if not hasattr(model, field):
            raise ValueError(
                f"{field} not found in {model.__name__}"
            )

        query_fields.append(getattr(model, field))

    query = db.session.query(*query_fields)

    filter_conditions = build_filters(model, filters)

    if filter_conditions:
        query = query.filter(*filter_conditions)

    results = [tuple(row) for row in query.all()]

    if sort:
        results = sorter(results)

    if include_empty:
        return DEFAULT_EMPTY_OPTION + results

    return results

def fetch_array(
    model,
    field,
    filters=None,
):
    """Fetch a flat list of one column's values.

    Read-only ``SELECT`` on a single column; app.py uses this for the
    lists of valid (not invalidated) part IDs fed to choice validators.

    Args:
        model: SQLAlchemy model class to query.
        field: Column name to select.
        filters: Optional :func:`build_filters`-style filter dict
            (typically ``{"valid": True}``).

    Returns:
        Flat list of the column's values, one per matching row, in
        database order. Never prefixed with an empty option.

    Raises:
        ValueError: when ``field`` is not an attribute of ``model``, to
            fail fast with a clear message instead of an opaque query error.
    """
    if not hasattr(model, field):
        raise ValueError(f"Field '{field}' does not exist on model '{model.__name__}'.")

    query = db.session.query(getattr(model, field))

    conditions = build_filters(model, filters)

    if conditions:
        query = query.filter(*conditions)

    return [x[0] for x in query.all()]


def fetch_available_ids(
    source_model,
    source_field,
    used_model,
    used_field,
    source_filters=None,
    used_filters=None,
):
    """Return source IDs that do not appear in a "used" table.

    Computes (in Python, not SQL) the set difference between the selected
    source column values and the used column values, so parts already
    referenced by a workflow row can be excluded from selection dropdowns.

    Example:
        fetch_available_ids(
            SensorTable,
            "id",
            KaptonGluingTable,
            "sensor_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )

    Read-only: two ``SELECT`` queries via ``db.session``; commits nothing.

    Args:
        source_model: Model providing candidate IDs (the inventory part).
        source_field: Column of ``source_model`` holding the candidate
            IDs (commonly the primary key).
        used_model: Model whose rows mark IDs as consumed.
        used_field: Column of ``used_model`` storing the referenced ID.
        source_filters: Optional filters for the source query (e.g.
            ``{"valid": True}`` to limit to non-invalidated parts).
        used_filters: Optional filters for the used query (e.g.
            ``{"valid": True}`` so invalidated workflow rows release
            their parts again).

    Returns:
        List of IDs present in the source query result but absent from
        the used query result, in set-iteration (arbitrary) order.

    Raises:
        ValueError: when ``source_field`` is missing on ``source_model``
            or ``used_field`` is missing on ``used_model``.
    """

    # -----------------------------
    # Validate fields
    # -----------------------------

    if not hasattr(source_model, source_field):
        raise ValueError(
            f"{source_field} not found in {source_model.__name__}"
        )

    if not hasattr(used_model, used_field):
        raise ValueError(
            f"{used_field} not found in {used_model.__name__}"
        )

    source_column = getattr(source_model, source_field)
    used_column = getattr(used_model, used_field)

    # -----------------------------
    # Source query
    # -----------------------------

    source_query = db.session.query(source_column)

    source_conditions = build_filters(
        source_model,
        source_filters,
    )

    if source_conditions:
        source_query = source_query.filter(*source_conditions)

    source_ids = {
        row[0]
        for row in source_query.all()
    }

    # -----------------------------
    # Used query
    # -----------------------------

    used_query = db.session.query(used_column)

    used_conditions = build_filters(
        used_model,
        used_filters,
    )

    if used_conditions:
        used_query = used_query.filter(*used_conditions)

    used_ids = {
        row[0]
        for row in used_query.all()
    }

    # -----------------------------
    # Available IDs
    # -----------------------------

    return list(source_ids - used_ids)


# =========================================================
# FOREIGN KEY HELPERS
# =========================================================

def get_related_model(model, foreign_key_field):
    """Resolve the model class a foreign key column points to.

    Introspects the model's SQLAlchemy relationships and returns the
    related class whose relationship has ``foreign_key_field`` among its
    local columns.

    Args:
        model: SQLAlchemy model class owning the foreign key column.
        foreign_key_field: Column name (e.g. ``"sensor_id"``).

    Returns:
        The related model class.

    Raises:
        ValueError: when no relationship of ``model`` uses
            ``foreign_key_field`` as a local column.
    """

    mapper = inspect(model)

    for rel in mapper.relationships:
        if any(col.name == foreign_key_field for col in rel.local_columns):
            return rel.mapper.class_

    raise ValueError(
        f"{foreign_key_field} is not a valid FK in {model.__name__}"
    )


def fetch_foreign_key_tuples(
    model,
    foreign_key_field,
    related_field,
    filters=None,
    related_filters=None,
    sort=True,
    include_empty=True,
):
    """Fetch ``(foreign key value, related label)`` choice tuples.

    Joins the model's foreign key column to the related model (aliased)
    and returns one tuple per referencing row, suitable for value/label
    dropdowns that must display the parent part's name instead of its ID.
    Note the join assumes the related model's primary key column is
    literally named ``id``. Read-only; commits nothing.

    Args:
        model: SQLAlchemy model class owning the foreign key.
        foreign_key_field: Column name of the foreign key on ``model``.
        related_field: Column of the related model to use as the label.
        filters: Optional :func:`build_filters`-style filters on
            ``model`` itself.
        related_filters: Optional filters applied to the aliased related
            model in the join.
        sort: Sort results alphabetically by label before prefixing the
            empty option.
        include_empty: When True (default), prefix ``("", "---")``.

    Returns:
        ``[(foreign_key_value, related_field_value), ...]`` plus the
        leading empty option when ``include_empty``.

    Raises:
        ValueError: when ``foreign_key_field`` is not a relationship FK
            of ``model`` (via :func:`get_related_model`) or
            ``related_field`` is missing on the related model.
    """

    related_model = get_related_model(
        model,
        foreign_key_field,
    )

    related_alias = aliased(related_model)

    foreign_column = getattr(model, foreign_key_field)

    if not hasattr(related_alias, related_field):
        raise ValueError(
            f"{related_field} not found in related model"
        )

    query = (
        db.session.query(
            foreign_column,
            getattr(related_alias, related_field),
        )
        .join(
            related_alias,
            foreign_column == related_alias.id
        )
    )

    main_filters = build_filters(model, filters)
    related_filter_conditions = build_filters(
        related_alias,
        related_filters,
    )

    if main_filters:
        query = query.filter(*main_filters)

    if related_filter_conditions:
        query = query.filter(*related_filter_conditions)

    results = [tuple(row) for row in query.all()]

    if sort:
        results = sort_alphabetically(results)

    if include_empty:
        return DEFAULT_EMPTY_OPTION + results

    return results


def get_table_data_dict_with_parent(model, session):
    """Build per-foreign-key column arrays of parent (related) row values.

    Loads all rows of ``model`` and, for every non-primary-key foreign
    key, collects the parent object's column values positionally aligned
    with the child rows. ``app.py`` uses this to render the parent-part
    columns shown next to each entry in table detail pages.

    Read-only via the ``session`` passed in (the caller's session); never
    commits or flushes.

    Args:
        model: SQLAlchemy model class to walk.
        session: SQLAlchemy session to query through (``db.session``).

    Returns:
        Dict ``{fk_column_name: {parent_column_name: [values...]}}`` where
        each list has one entry per row of ``model``, in query order;
        ``None`` fills positions whose row has no related parent object
        (or a NULL foreign key).
    """
    # Fetch all rows for the given model
    rows = session.query(model).all()

    # Introspect model to get columns and relationships
    mapper = inspect(model)
    relationships = mapper.relationships.values()
    primary_keys = {col.name for col in mapper.primary_key}

    # Map foreign key column names to their relationship names
    parent_relationship_name_id = {}
    for rel in relationships:
        for fk in rel.local_columns:
            if fk.name not in primary_keys:
                parent_relationship_name_id[fk.name] = rel.key

    # Prepare result structure: one entry per foreign key
    result = {fk_name: {} for fk_name in parent_relationship_name_id.keys()}
    for fk in result.keys():
        # Get the related model class for the foreign key
        related_model = getattr(
            model, parent_relationship_name_id[fk]
        ).property.mapper.class_
        # Initialize a list for each column in the related model
        for col in related_model.__table__.columns:
            result[fk][col.name] = []

    # Fill in data from related (parent) objects
    for row in rows:
        for fk in result.keys():
            parent_object = getattr(row, parent_relationship_name_id[fk])
            if parent_object is None:
                # If no related object, store None for each column
                for col in result[fk]:
                    result[fk][col].append(None)
            else:
                # Otherwise, store values from the related object
                for col in result[fk]:
                    result[fk][col].append(getattr(parent_object, col))

    return result


# =========================================================
# ARRAY HELPERS
# =========================================================

def tuples_to_array(tuple_list):
    """Extract labels from choice tuples, skipping the empty option.

    Args:
        tuple_list: ``[(value, label), ...]`` tuples, typically a
            :func:`fetch_tuples` result that carries the leading
            ``("", "---")`` placeholder.

    Returns:
        List of labels (second elements) with the first entry dropped.
    """
    return [x[1] for x in tuple_list[1:]]
