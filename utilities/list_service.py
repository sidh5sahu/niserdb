from database_tables import db, StationTable
from sqlalchemy import inspect
from sqlalchemy.orm import aliased, relationship


def filter_tuple_list(tuple_list, filter_value):
    return [(x, y) for x, y in tuple_list if x == "" or filter_value in y.lower()]


def sort_by_alphabetical_order(tuple_list):
    return sorted(tuple_list, key=lambda x: x[1])


# requires tuple of [(id, module_name)]
def sort_tuple_list_by_module_number(tuple_list):
    return sorted(
        tuple_list,
        key=lambda x: (  # sort x[1] on basis of x[1].split('-')[-1] and make it reversed
            int(x[1].split("-")[-1]) if x[1].split("-")[-1].isdigit() else -1
        ),
        reverse=True,
    )


# requires only module_name
def sort_list_by_module_number(modules):
    return sorted(
        modules,
        key=lambda x: (int(x.split("-")[-1]) if x.split("-")[-1].isdigit() else -1),
        reverse=True,
    )


def get_station_info():
    stations = db.session.query(StationTable.id, StationTable.station_name).all()
    formatted_stations = [
        (station_id, station_name) for station_id, station_name in stations
    ]
    return [("", "---")] + sort_by_alphabetical_order(formatted_stations)

def get_field_values_with_constraint(model, field_name, constraint, sort=True):
    try:
        # Get the primary key field name dynamically
        primary_key = inspect(model).primary_key[0].name

        # Ensure the requested field exists in the model
        if not hasattr(model, field_name):
            raise ValueError(f"Field '{field_name}' does not exist in {model.__name__}")

        # Query the database with the constraint
        query_results = (
            db.session.query(getattr(model, primary_key), getattr(model, field_name))
            .filter(constraint, model.valid == True)
            .all()
        )

        result_list = [tuple(record) for record in query_results]

        if sort:
            result_list = sort_by_alphabetical_order(result_list)
        return [("", "---")] + result_list

    except Exception as e:
        raise ValueError(f"Error retrieving data: {e}")


def get_field_values_with_id(model, *field_names, sort=True):
    try:
        # Get the primary key field name dynamically
        primary_key = inspect(model).primary_key[0].name

        # Ensure all requested fields exist in the model
        fields = [getattr(model, field_name) for field_name in field_names]

        # Query the database for the primary key and requested fields
        query_results = (
            db.session.query(getattr(model, primary_key), *fields)
            .filter(model.valid == True)
            .all()
        )

        result_list = [tuple(record) for record in query_results]

        if sort:
            result_list = sort_by_alphabetical_order(result_list)
        return [("", "---")] + result_list

    except AttributeError as e:
        raise ValueError(f"One or more fields do not exist in {model.__name__}: {e}")


def get_field_values_with_foreign_id_filter_disassemble(
    model, field_name, foreign_table_field_name, sort=True
):
    try:
        # Get the foreign key column from the model
        foreign_key_column = getattr(model, field_name)
        if not foreign_key_column:
            raise ValueError(f"Field '{field_name}' does not exist in {model.__name__}")
        # print(f"foreign key column: {foreign_key_column}")

        # Inspect relationships to find the referenced model
        mapper = inspect(model)
        relationships = {rel.key: rel for rel in mapper.relationships}

        # Find the relationship that matches the given foreign key field
        related_model = None
        for rel in relationships.values():
            if rel.local_columns and any(
                col.name == field_name for col in rel.local_columns
            ):
                related_model = rel.mapper.class_
                break

        if not related_model:
            raise ValueError(
                f"Field '{field_name}' is not a foreign key in {model.__name__}"
            )

        # Ensure the requested column exists in the related model
        if not hasattr(related_model, foreign_table_field_name):
            raise ValueError(
                f"Column '{foreign_table_field_name}' does not exist in {related_model.__name__}"
            )

        # Create an alias for the related table
        related_alias = aliased(related_model)

        # Query both the foreign key field from model and the requested field from the foreign table
        # Query with valid == True filters on both sides
        query_results = (
            db.session.query(
                foreign_key_column, getattr(related_alias, foreign_table_field_name)
            )
            .join(related_alias, foreign_key_column == related_alias.id)
            .filter(model.valid == True, related_alias.valid == True).filter(model.status != "Disassemble")
            .all()
        )

        result_list = [tuple(record) for record in query_results]

        if sort:
            result_list = sort_by_alphabetical_order(result_list)
        return [("", "---")] + result_list

    except AttributeError as e:
        raise ValueError(f"Error accessing attributes: {e}")


def get_field_values_with_foreign_id(
    model, field_name, foreign_table_field_name, sort=True
):
    try:
        # Get the foreign key column from the model
        foreign_key_column = getattr(model, field_name)
        if not foreign_key_column:
            raise ValueError(f"Field '{field_name}' does not exist in {model.__name__}")
        # print(f"foreign key column: {foreign_key_column}")

        # Inspect relationships to find the referenced model
        mapper = inspect(model)
        relationships = {rel.key: rel for rel in mapper.relationships}

        # Find the relationship that matches the given foreign key field
        related_model = None
        for rel in relationships.values():
            if rel.local_columns and any(
                col.name == field_name for col in rel.local_columns
            ):
                related_model = rel.mapper.class_
                break

        if not related_model:
            raise ValueError(
                f"Field '{field_name}' is not a foreign key in {model.__name__}"
            )

        # Ensure the requested column exists in the related model
        if not hasattr(related_model, foreign_table_field_name):
            raise ValueError(
                f"Column '{foreign_table_field_name}' does not exist in {related_model.__name__}"
            )

        # Create an alias for the related table
        related_alias = aliased(related_model)

        # Query both the foreign key field from model and the requested field from the foreign table
        # Query with valid == True filters on both sides
        query_results = (
            db.session.query(
                foreign_key_column, getattr(related_alias, foreign_table_field_name)
            )
            .join(related_alias, foreign_key_column == related_alias.id)
            .filter(model.valid == True, related_alias.valid == True)
            .all()
        )

        result_list = [tuple(record) for record in query_results]

        if sort:
            result_list = sort_by_alphabetical_order(result_list)
        return [("", "---")] + result_list

    except AttributeError as e:
        raise ValueError(f"Error accessing attributes: {e}")


def get_field_array_with_foreign_id(model, field_name, foreign_table_field_name):
    field_values = get_field_values_with_foreign_id(
        model, field_name, foreign_table_field_name
    )
    return [y for _, y in field_values[1:]]


def get_field_array_with_foreign_id_filter_disassemble(model, field_name, foreign_table_field_name):
    field_values = get_field_values_with_foreign_id_filter_disassemble(
        model, field_name, foreign_table_field_name
    )
    return [y for _, y in field_values[1:]]

def get_field_array(model, field_name):
    field_values = get_field_values_with_id(model, field_name)
    return [y for _, y in field_values[1:]]


def get_table_data_dict_with_parent(model, session):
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


def get_field_values_by_given_ids(model, list_pks, field_name, sort=True):
    records = [
        (row.id, getattr(row, field_name))
        for row in model.query.filter(model.id.in_(list_pks), model.valid == True).all()
    ]

    if sort:
        records = sort_by_alphabetical_order(records)
    return [("", "")] + records
