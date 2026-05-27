"""Remove module_carrier from HybridGluing

Revision ID: 7c998b50460a
Revises: 4957e3bfc2c6
Create Date: 2026-05-26 22:01:26.625323

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision = '7c998b50460a'
down_revision = '4957e3bfc2c6'
branch_labels = None
depends_on = None

def upgrade():
    # Get the underlying SQLAlchemy connection
    connection = op.get_bind()

    # 1. VALIDATE: Check for mismatches between HybridGluing and SensorGluing
    # We consider SensorGluing.module_carrier_id as "empty" if it is NULL or 0.
    # We check for mismatches where Hybrid has a valid ID but Sensor does not match it.
    mismatch_query = text("""
        SELECT h.id, h.module_carrier_id, s.module_carrier_id AS sensor_mcid
        FROM "HybridGluingTable" h
        JOIN "SensorGluingTable" s ON h.sensor_gluing_id = s.id
        WHERE h.module_carrier_id IS NOT NULL
          AND (
              s.module_carrier_id IS NULL
              OR s.module_carrier_id = 0
              OR s.module_carrier_id != h.module_carrier_id
          )
    """)

    # Execute the query and fetch results
    mismatches = connection.execute(mismatch_query).fetchall()

    # Optional: Print mismatches for debugging
    if mismatches:
        print("All module_carrier_id with  0 or None in SensorGluingTable will be replaced by HybridGluingTable.module_carrier_id.")
        print(f"Found {len(mismatches)} potential mismatches to resolve:")
        for i, mismatch in enumerate(mismatches):
            if mismatch[2] == 0:
                pass
            elif mismatch[2] is None:
                pass
            else:
                print(f"{i}: Hybrid ID {mismatch[0]}, Hybrid MCID {mismatch[1]}, Sensor MCID {mismatch[2]}")

    # Only raise error if there are actual conflicts (Hybrid != Sensor and Sensor is not empty)
    # If Sensor is NULL or 0, we will fix it in the next step, so we don't abort.
    # However, if Sensor has a *different* non-zero ID, that is a conflict.
    conflict_query = text("""
        SELECT h.id, h.module_carrier_id, s.module_carrier_id AS sensor_mcid
        FROM "HybridGluingTable" h
        JOIN "SensorGluingTable" s ON h.sensor_gluing_id = s.id
        WHERE h.module_carrier_id IS NOT NULL
          AND s.module_carrier_id IS NOT NULL
          AND s.module_carrier_id != 0
          AND h.module_carrier_id != s.module_carrier_id
    """)
    conflicts = connection.execute(conflict_query).fetchall()

    if conflicts:
        raise RuntimeError(
            f"Migration aborted: Found {len(conflicts)} rows where HybridGluingTable.module_carrier_id "
            f"does not match SensorGluingTable.module_carrier_id (and Sensor is not NULL/0). "
            f"Please resolve data inconsistencies before proceeding."
        )

    # 2. AGGREGATE: Copy values to SensorGluingTable where it's currently NULL or 0
    # SQLite compatible UPDATE using a correlated subquery
    # This updates SensorGluing.module_carrier_id with HybridGluing.module_carrier_id
    # if SensorGluing.module_carrier_id is NULL or 0, and HybridGluing has a valid ID.
    update_query = text("""
        UPDATE "SensorGluingTable"
        SET module_carrier_id = (
            SELECT h.module_carrier_id
            FROM "HybridGluingTable" h
            WHERE h.sensor_gluing_id = "SensorGluingTable".id
            AND h.module_carrier_id IS NOT NULL
        )
        WHERE module_carrier_id IS NULL OR module_carrier_id = 0
    """)
    connection.execute(update_query)

    # 3. DROP COLUMN: Remove module_carrier_id from HybridGluingTable
    # Note: Alembic's batch_alter_table is required for SQLite.
    # We simply drop the column. The foreign key constraint is dropped automatically
    # with the column in SQLite's batch process.
    with op.batch_alter_table('HybridGluingTable', schema=None) as batch_op:
        batch_op.drop_column('module_carrier_id')


def downgrade():
    # 1. ADD COLUMN BACK: Restore module_carrier_id to HybridGluingTable
    with op.batch_alter_table('HybridGluingTable', schema=None) as batch_op:
        batch_op.add_column(sa.Column('module_carrier_id', sa.INTEGER(), nullable=True))
        # Re-create the foreign key constraint
        batch_op.create_foreign_key(
            'fk_hybrid_gluing_module_carrier_id_module_carrier_table',
            'ModuleCarrierTable',
            ['module_carrier_id'],
            ['id']
        )

    # 2. RESTORE DATA: Copy module_carrier_id from SensorGluing back to HybridGluing
    # SQLite compatible UPDATE using a correlated subquery
    restore_query = text("""
        UPDATE "HybridGluingTable"
        SET module_carrier_id = (
            SELECT s.module_carrier_id
            FROM "SensorGluingTable" s
            WHERE s.id = "HybridGluingTable".sensor_gluing_id
            AND s.module_carrier_id IS NOT NULL
            AND s.module_carrier_id != 0
        )
        WHERE module_carrier_id IS NULL
    """)
    connection = op.get_bind()
    connection.execute(restore_query)
