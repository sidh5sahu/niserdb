"""Add cooment, parent_history, used in StumpBridgeTable

Revision ID: a5bb661412a8
Revises: 327ee31c3f04
Create Date: 2026-05-14 16:46:19.247082

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'a5bb661412a8'
down_revision = '327ee31c3f04'
branch_labels = None
depends_on = None

import sqlite3
import sys
from pathlib import Path
from typing import List, Tuple, Any

# ----------------------------------------------------------------------
# ─── CONFIGURATION ─────────────────────────────────────────────────────
# ----------------------------------------------------------------------

# Path to the SQLite database file.
# Path to the SQLite database file.
# Name of the column that stores the user name in UserTable.
USER_NAME_COL = "username"          # change if your column is called differently

# Name of the column that stores the working date‑time in DateTimeTable.
DATETIME_COL = "working_datetime"    # change if your column is called differently

# ----------------------------------------------------------------------
# ─── DEFINE THE RELATIONS (X, Y, y_id, parent_name) ───────────────────
# ----------------------------------------------------------------------
# Add as many tuples as you need.  The order is irrelevant.
# Example (using the tables you posted):
LINK_DEFINITIONS: List[Tuple[str, str, str, str]] = [
    # (child_table, parent_table, child_fk_column_in_parent, parent_name_column)
    ("SensorTable", "SensorGluingTable", "top_sensor_id", "module_id"),
    ("SensorTable", "SensorGluingTable", "bottom_sensor_id", "module_id"),
    ("FEHTable", "SkeletonTable", "feh_L_id", "skeleton_id"),
    ("FEHTable", "SkeletonTable", "feh_R_id", "skeleton_id"),
    ("SEHTable", "SkeletonTable", "seh_id", "skeleton_id"),
    ("MainBridgeTable", "SensorGluingTable", "main_bridge_R_id", "module_id"),
    ("MainBridgeTable", "SensorGluingTable", "main_bridge_L_id", "module_id"),
    ("StumpBridgeTable", "SensorGluingTable", "stump_bridge_seh_id", "module_id"),
    ("StumpBridgeTable", "SensorGluingTable", "stump_bridge_gb_id", "module_id"),
    ("ModuleCarrierTable", "SensorGluingTable", "module_carrier_id", "module_id"),
    ("ModuleCarrierTable", "HybridGluingTable", "module_carrier_id", "module_id"),
    ("GroundBalancerTable", "SkeletonTable", "ground_balancer_id", "skeleton_id"),
    ("VTRxTable", "SkeletonTable", "vtrx_id", "skeleton_id"),
    ("SkeletonTable", "HybridGluingTable", "skeleton_id", "module_id"),
    ("SensorGluingTable", "HybridGluingTable", "sensor_gluing_id", "module_id"),
    # ("OtherChild", "OtherParent", "child_id", "parent_label"),
]

# ----------------------------------------------------------------------
# ─── HELPER FUNCTIONS ───────────────────────────────────────────────────
# ----------------------------------------------------------------------


def dict_factory(cursor: sqlite3.Cursor, row: sqlite3.Row) -> dict:
    """Make sqlite rows behave like dictionaries."""
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


def fetch_one(cursor: sqlite3.Cursor, sql: str, params: Tuple[Any, ...]) -> dict:
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return dict_factory(cursor, row) if row else None


def fetch_all(cursor: sqlite3.Cursor, sql: str, params: Tuple[Any, ...]) -> List[dict]:
    cursor.execute(sql, params)
    return [dict_factory(cursor, r) for r in cursor.fetchall()]


def build_history_entry(parent_id: int, parent_name: str, datetime_str: str, user_name: str) -> str:
    """Return the text that will be appended to parent_history."""
    return f"Attached to <{parent_id}> {parent_name} at {datetime_str[:16]} by {user_name}"


# ----------------------------------------------------------------------
# ─── CORE LOGIC ────────────────────────────────────────────────────────
# ----------------------------------------------------------------------


def process_one_link(
    conn: sqlite3.Connection,
    child_tbl: str,
    parent_tbl: str,
    child_fk_col: str,
    parent_name_col: str,
) -> None:
    """
    Process a single (X, Y, y_id, parent_name) definition.
    """

    cur = conn.cursor()
    # ------------------------------------------------------------------
    # 1️⃣  Get *all* child rows – we will work on them one‑by‑one.
    # ------------------------------------------------------------------
    cur.execute(f"SELECT id FROM {child_tbl}")
    child_ids = [row[0] for row in cur.fetchall()]

    # ------------------------------------------------------------------
    # 2️⃣  For each child row look for matching rows in the parent table.
    # ------------------------------------------------------------------
    for child_id in child_ids:
        # SELECT id, date_time_id, user_id, {parent_name_col}
        # FROM {parent_tbl}
        # WHERE {child_fk_col} = ?
        sql_parent = f"""
            SELECT
                id,
                date_time_id,
                user_id,
                {parent_name_col} AS parent_name
            FROM {parent_tbl}
            WHERE {child_fk_col} = ?
        """
        parent_rows = fetch_all(cur, sql_parent, (child_id,))

        if not parent_rows:
            # No match → nothing to do for this child row.
            continue

        # ------------------------------------------------------------------
        # 3️⃣  Build the history strings for every matching parent row.
        # ------------------------------------------------------------------
        history_lines: List[str] = []

        for prow in parent_rows:
            # a) Resolve the working date‑time
            dt_sql = f"SELECT {DATETIME_COL} AS dt FROM DateTimeTable WHERE id = ?"
            dt_row = fetch_one(cur, dt_sql, (prow["date_time_id"],))
            working_dt = dt_row["dt"] if dt_row else "UNKNOWN_DATETIME"

            # b) Resolve the user name
            user_sql = f"""
                SELECT {USER_NAME_COL} AS uname
                FROM UserTable
                WHERE id = ?
            """
            user_row = fetch_one(cur, user_sql, (prow["user_id"],))
            user_name = user_row["uname"] if user_row else "UNKNOWN_USER"

            # c) Assemble a single line
            line = build_history_entry(
                parent_id=prow["id"],
                parent_name=prow["parent_name"],
                datetime_str=working_dt,
                user_name=user_name,
            )
            history_lines.append(line)

        # ------------------------------------------------------------------
        # 4️⃣  Update the child row:
        #     • set used = 1
        #     • append (or create) the parent_history column
        # ------------------------------------------------------------------
        # First fetch the *existing* parent_history (if any) so we can
        # preserve earlier information.
        cur.execute(
            f"SELECT parent_history FROM {child_tbl} WHERE id = ?", (child_id,)
        )
        existing_history = cur.fetchone()
        if existing_history is None:
            raise RuntimeError(f"Child row id={child_id} disappeared while we were processing.")
        existing_text = existing_history[0] or ""

        # Combine old + new (new lines always go *after* the old content)
        combined_history = (
            existing_text.rstrip("\n") + ("\n" if existing_text else "")
            + "\n".join(history_lines)
        )

        # check combined_history for unique lines
        combined_history = "\n".join(set(combined_history.split("\n")))

        # Perform the UPDATE
        cur.execute(
            f"""
            UPDATE {child_tbl}
            SET used = 1,
                parent_history = ?
            WHERE id = ?
            """,
            (combined_history, child_id),
        )
        # (Optionally) you could also set a timestamp column here, e.g.
        #   last_update = CURRENT_TIMESTAMP

        # ------------------------------------------------------------------
        # 5️⃣  Commit per child row – this keeps the transaction small and
        #     makes it easier to see progress if you run the script for
        #     very large tables.
        # ------------------------------------------------------------------
        print(
            f"[{child_tbl}] id={child_id} → used=1, added {len(history_lines)} history line(s)."
        )


def populate_used_and_parent_history(conn) -> None:
    # --------------------------------------------------------------
    # Open a connection with row_factory = sqlite3.Row for dict‑like access
    # --------------------------------------------------------------
    conn.row_factory = sqlite3.Row

    try:
        for child_tbl, parent_tbl, child_fk_col, parent_name_col in LINK_DEFINITIONS:
            print(f"\n🔎  Processing link: {child_tbl} ← {parent_tbl} (FK={child_fk_col})")
            process_one_link(
                conn,
                child_tbl=child_tbl,
                parent_tbl=parent_tbl,
                child_fk_col=child_fk_col,
                parent_name_col=parent_name_col,
            )
    finally:
        print("\n✅  Finished.")


def upgrade():
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('StumpBridgeTable', schema=None) as batch_op:
        batch_op.add_column(sa.Column('comment', sa.String(), nullable=True))
        batch_op.add_column(sa.Column('used', sa.Boolean(), nullable=False, server_default=sa.text('0')))
        batch_op.add_column(sa.Column('parent_history', sa.String(), nullable=True))

    # ### end Alembic commands ###
    conn = op.get_bind().connection
    populate_used_and_parent_history(conn)

def downgrade():
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('StumpBridgeTable', schema=None) as batch_op:
        batch_op.drop_column('parent_history')
        batch_op.drop_column('used')
        batch_op.drop_column('comment')

    # ### end Alembic commands ###
