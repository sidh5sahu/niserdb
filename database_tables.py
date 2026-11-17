from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import ForeignKey, MetaData
from sqlalchemy.orm import relationship
from sqlalchemy import Integer, String, Boolean, DateTime, Text, Float, Date, Enum
import os
import datetime


class Base(DeclarativeBase):
    """Declarative base class for every ORM model in this module.

    The module-level ``db`` object is built as
    ``SQLAlchemy(model_class=Base, metadata=metadata)`` using a MetaData with
    explicit naming conventions, so all tables below share that metadata and
    constraint naming scheme.
    """
    pass


conventions = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
}
metadata = MetaData(naming_convention=conventions)
db = SQLAlchemy(model_class=Base, metadata=metadata)


# for each table add one extra field (for foreign key )
# --------------------- Authentication part -----------------------------------
# There are some unique field requirements in some database tables so later add something
# so that it check it then return something without giving any error.
class UserTable(UserMixin, db.Model):
    """Application user; one row per login account.

    Used by Flask-Login (``UserMixin``) for authentication and referenced by
    nearly every workflow and visual-inspection table as the operator who
    performed the recorded action.

    Attributes:
        id: Primary key.
        username: Unique login name (String(100), unique).
        password: PBKDF2-SHA256 password hash (String(100)); never plain text.
        name: Display name of the user (String(100)).
        created_at: Account creation timestamp; defaults to UTC now.
        is_active: Login-allowed flag; defaults to True.
        elog: Elog entries authored by this user (back_populates "user").
        station / jig / material_receiver_common: Rows this user created in
            the respective tables.
        iv_cv_qc / v_sensor / v_feh / v_seh / v_main_bridge / v_stump_bridge:
            IVCVQC and visual-inspection rows authored by this user.
        kapton_gluing / sensor_hv_tail_bonding / sensor_hv_tail_pull_test / sensor_hv_tail_encapsulation / hv / iv / sensor_gluing / needle_metrology / skeleton / skeleton_test / hybrid_gluing / ready_for_encapsulation / module_encapsulation / module_encapsulation_glue_height_test / pull_test / wire_bonding / noise_test / module_final / module_additional_comment: Workflow
            rows authored by this user in the named table.
        run_start_burnin_test: Burnin runs started by this user
            (BurninTestTable.run_start_user_id).
        run_stop_burnin_test: Burnin runs stopped by this user
            (BurninTestTable.run_stop_user_id).
    """
    __tablename__ = "UserTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # ---------------------------- Fields ------------------------------
    username: Mapped[str] = mapped_column(
        String(100), unique=True
    )  # Username as a unique field
    password: Mapped[str] = mapped_column(String(100))  # Password field
    name: Mapped[str] = mapped_column(String(100))  # Name field
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, default=datetime.datetime.utcnow
    )  # Timestamp
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )  # Boolean field for active status
    # --------------------------- Child Tables --------------------------------------
    elog = relationship("ElogTable", back_populates="user")
    station = relationship("StationTable", back_populates="user")
    jig = relationship("JigTable", back_populates="user")
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="user"
    )

    iv_cv_qc = relationship("IVCVQCTable", back_populates="user")
    v_sensor = relationship("VSensorTable", back_populates="user")
    v_feh = relationship("VFEHTable", back_populates="user")
    v_seh = relationship("VSEHTable", back_populates="user")
    v_main_bridge = relationship("VMainBridgeTable", back_populates="user")
    v_stump_bridge = relationship("VStumpBridgeTable", back_populates="user")
    kapton_gluing = relationship("KaptonGluingTable", back_populates="user")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="user"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="user"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="user"
    )
    hv = relationship("HVTable", back_populates="user")
    iv = relationship("IVTable", back_populates="user")
    sensor_gluing = relationship("SensorGluingTable", back_populates="user")
    needle_metrology = relationship("NeedleMetrologyTable", back_populates="user")
    skeleton_test = relationship("SkeletonTestTable", back_populates="user")
    skeleton = relationship("SkeletonTable", back_populates="user")
    hybrid_gluing = relationship("HybridGluingTable", back_populates="user")
    ready_for_encapsulation = relationship(
        "ReadyForEncapsulationTable", back_populates="user"
    )
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="user"
    )
    module_encapsulation_glue_height_test = relationship(
        "ModuleEncapsulationGlueHeightTestTable", back_populates="user"
    )
    pull_test = relationship("PullTestTable", back_populates="user")
    wire_bonding = relationship("WireBondingTable", back_populates="user")
    noise_test = relationship("NoiseTestGiphtTable", back_populates="user")
    module_final = relationship("ModuleFinalTable", back_populates="user")
    module_additional_comment = relationship(
        "ModuleAdditionalCommentTable", back_populates="user"
    )
    run_start_burnin_test = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.run_start_user_id]",
        back_populates="run_start_user",          # matches the child side name
    )

    run_stop_burnin_test = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.run_stop_user_id]",
        back_populates="run_stop_user",           # matches the child side name
    )


class DateTimeTable(db.Model):
    """Timestamp pair shared by workflow rows; one row records when the
    step's work was done plus when the DB row was inserted.

    Nearly every workflow, visual-inspection and QC table carries a
    ``date_time_id`` FK here, so this is the single place where the
    "working" time (physical action time, entered by the operator) and the
    audit insertion time are captured.

    Attributes:
        id: Primary key.
        working_datetime: Date/time the physical work was performed
            (DateTime, not null).
        record_insertion_datetime: When the row was written to the DB
            (DateTime, default ``datetime.now``).
        relationships: Child rows pointing at this record via their
            ``date_time_id`` FK, one ``back_populates "date_time"``
            relationship per table: station / elog /
            material_receiver_common / v_sensor / v_feh / v_seh /
            v_main_bridge / v_stump_bridge / kapton_gluing /
            sensor_hv_tail_encapsulation / hv / iv / needle_metrology /
            skeleton / skeleton_test / hybrid_gluing /
            ready_for_encapsulation / module_encapsulation /
            module_encapsulation_glue_height_test / pull_test /
            wire_bonding / noise_test / module_final /
            module_additional_comment / kapton_gluing / iv_cv_qc.
        run_start_burnin_test: Burnin runs whose start timestamp is this row
            (``BurninTestTable.run_start_date_time_id``).
        run_stop_burnin_test: Burnin runs whose stop timestamp is this row
            (``BurninTestTable.run_stop_date_time_id``).
    """
    __tablename__ = "DateTimeTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # --------------------------Fields------------------------------------------------
    working_datetime: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    record_insertion_datetime: Mapped[datetime.datetime] = mapped_column(
        DateTime, default=datetime.datetime.now
    )
    # ------------------------- Child Tables ------------------------------------------
    station = relationship("StationTable", back_populates="date_time")
    elog = relationship("ElogTable", back_populates="date_time")
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="date_time"
    )
    v_sensor = relationship("VSensorTable", back_populates="date_time")
    v_feh = relationship("VFEHTable", back_populates="date_time")
    v_seh = relationship("VSEHTable", back_populates="date_time")
    v_main_bridge = relationship("VMainBridgeTable", back_populates="date_time")
    v_stump_bridge = relationship("VStumpBridgeTable", back_populates="date_time")
    kapton_gluing = relationship("KaptonGluingTable", back_populates="date_time")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="date_time"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="date_time"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="date_time"
    )
    hv = relationship("HVTable", back_populates="date_time")
    iv = relationship("IVTable", back_populates="date_time")
    sensor_gluing = relationship("SensorGluingTable", back_populates="date_time")
    needle_metrology = relationship("NeedleMetrologyTable", back_populates="date_time")
    skeleton_test = relationship("SkeletonTestTable", back_populates="date_time")
    skeleton = relationship("SkeletonTable", back_populates="date_time")
    hybrid_gluing = relationship("HybridGluingTable", back_populates="date_time")
    ready_for_encapsulation = relationship(
        "ReadyForEncapsulationTable", back_populates="date_time"
    )
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="date_time"
    )
    module_encapsulation_glue_height_test = relationship(
        "ModuleEncapsulationGlueHeightTestTable", back_populates="date_time"
    )
    pull_test = relationship("PullTestTable", back_populates="date_time")
    wire_bonding = relationship("WireBondingTable", back_populates="date_time")
    noise_test = relationship("NoiseTestGiphtTable", back_populates="date_time")
    module_final = relationship("ModuleFinalTable", back_populates="date_time")
    module_additional_comment = relationship(
        "ModuleAdditionalCommentTable", back_populates="date_time"
    )
    run_start_burnin_test = relationship(
        "BurninTestTable",
        foreign_keys="BurninTestTable.run_start_date_time_id",
        back_populates="run_start_date_time",
    )

    run_stop_burnin_test = relationship(
        "BurninTestTable",
        foreign_keys="BurninTestTable.run_stop_date_time_id",
        back_populates="run_stop_date_time",
    )


class StationTable(db.Model):
    """Physical workstation where a workflow step was performed; one row per
    distinct station (name + location combination).

    Workflow and visual-inspection rows point here via ``station_id`` to
    record where the step happened.

    Attributes:
        id: Primary key.
        station_name: Name of the station (String(100), not null).
        station_location: Location of the station (String(100), not null).
        comment: Free-text note (String(4000), null).
        date_time_id: FK to DateTimeTable (not null), giving this station
            record's working/insertion timestamps.
        date_time: Related DateTimeTable row (back_populates "station").
        files: Files attached to the station record (String(4000), not null).
        is_active: Whether the station is currently in use; default True.
        valid: Soft-delete flag (invalidate); default True.
        user_id: FK to UserTable (not null), operator who registered the
            station.
        user: Related UserTable row (back_populates "station").
        relationships: Child rows performed at this station via their
            ``station_id`` FK, one ``back_populates "station"``
            relationship per table: material_receiver_common / v_sensor /
            v_feh / v_seh / v_main_bridge / v_stump_bridge /
            kapton_gluing / sensor_hv_tail_bonding /
            sensor_hv_tail_pull_test / sensor_hv_tail_encapsulation / hv /
            iv / sensor_gluing / needle_metrology / skeleton_test /
            hybrid_gluing / module_encapsulation / pull_test /
            wire_bonding / noise_test / burnin_test.
    """
    __tablename__ = "StationTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # ------------------------------- Fields ---------------------------
    station_name: Mapped[str] = mapped_column(String(100), nullable=False)
    station_location: Mapped[str] = mapped_column(String(100), nullable=False)
    comment: Mapped[str] = mapped_column(String(4000))
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="station")
    files: Mapped[str] = mapped_column(String(4000), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )  # Boolean field for active status
    valid: Mapped[str] = mapped_column(Boolean, default=True)
    # ----------------------------- Parent Tables ---------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="station")
    # ----------------------------- Child Tables ----------------------------------
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="station"
    )
    v_sensor = relationship("VSensorTable", back_populates="station")
    v_feh = relationship("VFEHTable", back_populates="station")
    v_seh = relationship("VSEHTable", back_populates="station")
    v_main_bridge = relationship("VMainBridgeTable", back_populates="station")
    v_stump_bridge = relationship("VStumpBridgeTable", back_populates="station")
    kapton_gluing = relationship("KaptonGluingTable", back_populates="station")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="station"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="station"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="station"
    )
    hv = relationship("HVTable", back_populates="station")
    iv = relationship("IVTable", back_populates="station")
    sensor_gluing = relationship("SensorGluingTable", back_populates="station")
    needle_metrology = relationship("NeedleMetrologyTable", back_populates="station")
    skeleton_test = relationship("SkeletonTestTable", back_populates="station")
    hybrid_gluing = relationship("HybridGluingTable", back_populates="station")
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="station"
    )
    pull_test = relationship("PullTestTable", back_populates="station")
    wire_bonding = relationship("WireBondingTable", back_populates="station")
    noise_test = relationship("NoiseTestGiphtTable", back_populates="station")
    burnin_test = relationship("BurninTestTable", back_populates="station")


class TempHumiDewTable(db.Model):
    """Environmental conditions under which a workflow/gluing step was
    performed; one row per ambient reading.

    Gluing and testing steps are humidity/temperature sensitive, so workflow
    and visual-inspection rows reference this via ``temp_humi_dew_id``.

    Attributes:
        id: Primary key.
        temperature: Ambient temperature in degrees Celsius (Float, not
            null); see ``utilities/calculate_dew_point.py``.
        dew_point: Dew point in degrees Celsius (Float, not null); the
            sentinel ``-999`` is stored when the calculation failed.
        humidity: Relative humidity in percent (Float, not null).
        relationships: Child rows recorded under these conditions via
            their ``temp_humi_dew_id`` FK, one ``back_populates
            "temp_humi_dew"`` relationship per table:
            material_receiver_common / hybrid_gluing / sensor_gluing /
            module_encapsulation / module_encapsulation_glue_height_test /
            pull_test / wire_bonding / noise_test / needle_metrology /
            skeleton / skeleton_test / hv / iv / v_sensor / v_feh / v_seh /
            v_main_bridge / v_stump_bridge / kapton_gluing /
            sensor_hv_tail_bonding / sensor_hv_tail_pull_test /
            sensor_hv_tail_encapsulation.
    """
    __tablename__ = "TempHumiDewTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    dew_point: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    # ------------------------------- Parent Tables -------------------------
    # -------------------------------- Child Tables --------------------------
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="temp_humi_dew"
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="temp_humi_dew")
    sensor_gluing = relationship("SensorGluingTable", back_populates="temp_humi_dew")
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="temp_humi_dew"
    )
    module_encapsulation_glue_height_test = relationship(
        "ModuleEncapsulationGlueHeightTestTable", back_populates="temp_humi_dew"
    )
    pull_test = relationship("PullTestTable", back_populates="temp_humi_dew")
    wire_bonding = relationship("WireBondingTable", back_populates="temp_humi_dew")
    noise_test = relationship("NoiseTestGiphtTable", back_populates="temp_humi_dew")
    needle_metrology = relationship(
        "NeedleMetrologyTable", back_populates="temp_humi_dew"
    )
    skeleton_test = relationship("SkeletonTestTable", back_populates="temp_humi_dew")
    skeleton = relationship("SkeletonTable", back_populates="temp_humi_dew")
    hv = relationship("HVTable", back_populates="temp_humi_dew")
    iv = relationship("IVTable", back_populates="temp_humi_dew")
    v_sensor = relationship("VSensorTable", back_populates="temp_humi_dew")
    v_feh = relationship("VFEHTable", back_populates="temp_humi_dew")
    v_seh = relationship("VSEHTable", back_populates="temp_humi_dew")
    v_main_bridge = relationship("VMainBridgeTable", back_populates="temp_humi_dew")
    v_stump_bridge = relationship("VStumpBridgeTable", back_populates="temp_humi_dew")
    kapton_gluing = relationship("KaptonGluingTable", back_populates="temp_humi_dew")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="temp_humi_dew"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="temp_humi_dew"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="temp_humi_dew"
    )


class ElogTable(db.Model):
    """Electronic-logbook audit record; one row per add/update/invalidate
    action performed on another table's row.

    Written by the app's row-add, update and invalidate flows to keep a
    human-readable history of what was done to which row by whom.

    Attributes:
        id: Primary key.
        date_time_id: FK to DateTimeTable (not null) for when the elog entry
            was made.
        date_time: Related DateTimeTable row (back_populates "elog").
        user_id: FK to UserTable (not null), the operator who performed the
            action.
        user: Related UserTable row (back_populates "elog").
        action: Short free-form action verb describing the change, e.g.
            "added", "Updated", "Invalidated" or "Disassembled" (String(255),
            not null).
        table_name: Name of the table the action was performed on
            (String(255), not null).
        table_rows: Row identifier(s) the action targeted (String(400), not
            null).
        remarks_material_receiver: Free-text remarks, used by material
            receiving flows (String(4000), null).
    """
    __tablename__ = "ElogTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="elog")
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="elog")
    action: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # out of "added", "updated" and "invalidated"
    table_name: Mapped[str] = mapped_column(String(255), nullable=False)
    table_rows: Mapped[str] = mapped_column(String(400), nullable=False)
    remarks_material_receiver: Mapped[str] = mapped_column(String(4000), nullable=True)


# ----------------  All tables linked to Material Receiver _--------------------------!
# ---- will be refered to the material table -----------------
# material id ,
class MaterialReceivingCommonTable(db.Model):
    """Material-receiving record; one row per delivery of parts into the
    inventory — the common parent of every part (jig, module carrier,
    sensor, FEH, SEH, bridge, kapton, glue, wire etc.).

    Each part row in the individual part tables points here via
    ``material_receiver_common_id``, so the receiving context (supplier, PO
    number, date, station, environmental conditions) is shared.

    Attributes:
        id: Primary key.
        received_from: Supplier/source the material came from (String(255),
            not null).
        po_number: Purchase order number (String(255), null).
        material_name: Name of the received material (String(255), not
            null).
        files: Image paths for the received material (String(1000), null).
        comment: Additional free-text comments (String(4000), null).
        status: QC status chosen from STATUS_LIST ("", "Good", "Bad",
            "Damaged", "Needs retest", "Needs repair", "Untested",
            "Under test", "Not Usable") (String(255), null).
        status_history: Human-readable log of status changes so far
            (String, null).
        valid: Soft-delete flag; valid=False marks the receiving record
            invalidated (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator who recorded the
            receipt.
        user: Related UserTable row (back_populates
            "material_receiver_common").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "material_receiver_common").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "material_receiver_common").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates
            "material_receiver_common").
        parts: The part rows received under this record, via their
            ``material_receiver_common_id`` FK — one relationship per part
            table: sensor / feh / seh / main_bridge / stump_bridge /
            kapton_strips / ground_balancer / vtrx / glue / bond_wire /
            wire_bonder_wedge_tool / other / jig / module_carrier.
    """
    __tablename__ = "MaterialReceivingCommonTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields
    received_from: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Who the material was received from
    po_number: Mapped[str] = mapped_column(
        String(255), nullable=True
    )  # Purchase order number
    material_name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Name of the material
    files: Mapped[str] = mapped_column(String(1000), nullable=True)  # Image path
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    #  ------------------------------- Parent Tables ---------------------------------
    user_id: Mapped[int] = mapped_column(
        ForeignKey("UserTable.id"), nullable=False
    )  # Link to User table
    user = relationship("UserTable", back_populates="material_receiver_common")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )  # Link to DateTime table
    date_time = relationship("DateTimeTable", back_populates="material_receiver_common")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )  # Link to TempHumiDew table
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="material_receiver_common"
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="material_receiver_common")
    # ------------------------------- Child Tables ------------------------------------
    sensor = relationship("SensorTable", back_populates="material_receiver_common")
    feh = relationship("FEHTable", back_populates="material_receiver_common")
    seh = relationship("SEHTable", back_populates="material_receiver_common")
    main_bridge = relationship(
        "MainBridgeTable", back_populates="material_receiver_common"
    )
    stump_bridge = relationship(
        "StumpBridgeTable", back_populates="material_receiver_common"
    )
    kapton_strips = relationship(
        "KaptonStripsTable", back_populates="material_receiver_common"
    )
    ground_balancer = relationship(
        "GroundBalancerTable", back_populates="material_receiver_common"
    )
    vtrx = relationship("VTRxTable", back_populates="material_receiver_common")
    glue = relationship("GlueTable", back_populates="material_receiver_common")
    bond_wire = relationship("BondWireTable", back_populates="material_receiver_common")
    wire_bonder_wedge_tool = relationship(
        "WireBonderWedgeToolTable", back_populates="material_receiver_common"
    )
    other = relationship("OtherTable", back_populates="material_receiver_common")
    jig = relationship("JigTable", back_populates="material_receiver_common")
    module_carrier = relationship(
        "ModuleCarrierTable", back_populates="material_receiver_common"
    )


# ---------------------------------------------------------------------------------------
# ----------------------------- Material Tables -------------------
# foreign key : Module , Visual table , temp_humi_dew , Datetime , matreccomm., bareModule id and Skeleton test id
class JigTable(db.Model):
    """Inventory part: an assembly jig or tool used at workflow steps; one
    row per jig instance.

    Jigs double as skeleton carriers and bending tools (see SkeletonTable),
    and are referenced by the gluing/bonding/metrology workflow tables.

    Attributes:
        id: Primary key.
        name: Name of the jig (String(100), not null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null); the receipt this jig arrived with.
        material_receiver_common: Related receiving row (back_populates
            "jig").
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Human-readable log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag; True once the jig has been used in assembly
            (Boolean, not null, default False).
        comment: Free-text note (String, null).
        files: Attached file paths (String, null).
        user_id: FK to UserTable (not null).
        user: Related UserTable row (back_populates "jig").
        skeleton_carrier: Skeleton rows where this jig is the carrier
            (``SkeletonTable.carrier_id``, back_populates "carrier").
        skeleton_bending_tool_seh: Skeleton rows where this jig is the SEH
            bending tool (``SkeletonTable.bending_tool_seh_id``).
        skeleton_bending_tool_gb: Skeleton rows where this jig is the ground
            balancer bending tool (``SkeletonTable.bending_tool_gb_id``).
        workflows: Workflow rows that used this jig, via their respective
            jig FK — one relationship per table: hybrid_gluing /
            pull_test / wire_bonding_top / wire_bonding_bottom /
            sensor_gluing / needle_metrology / kapton_gluing /
            sensor_hv_tail_bonding / sensor_hv_tail_pull_test /
            sensor_hv_tail_encapsulation / module_encapsulation /
            module_encapsulation_glue_height_test.
    """
    __tablename__ = "JigTable"

    # fields
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="jig"
    )
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    #  ------------------------------- Parent Tables ---------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="jig")
    skeleton_carrier = relationship(
        "SkeletonTable",
        foreign_keys="[SkeletonTable.carrier_id]",
        back_populates="carrier",
    )
    skeleton_bending_tool_seh = relationship(
        "SkeletonTable",
        foreign_keys="[SkeletonTable.bending_tool_seh_id]",
        back_populates="bending_tool_seh",
    )
    skeleton_bending_tool_gb = relationship(
        "SkeletonTable",
        foreign_keys="[SkeletonTable.bending_tool_gb_id]",
        back_populates="bending_tool_gb",
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="jig")
    pull_test = relationship("PullTestTable", back_populates="jig")
    wire_bonding_top = relationship(
        "WireBondingTable",
        foreign_keys="[WireBondingTable.top_jig_id]",
        back_populates="top_jig",
    )
    wire_bonding_bottom = relationship(
        "WireBondingTable",
        foreign_keys="[WireBondingTable.bottom_jig_id]",
        back_populates="bottom_jig",
    )
    sensor_gluing = relationship("SensorGluingTable", back_populates="jig")
    needle_metrology = relationship("NeedleMetrologyTable", back_populates="jig")
    kapton_gluing = relationship("KaptonGluingTable", back_populates="jig")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="jig"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="jig"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="jig"
    )
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="jig"
    )
    module_encapsulation_glue_height_test = relationship(
        "ModuleEncapsulationGlueHeightTestTable", back_populates="jig"
    )


class ModuleCarrierTable(db.Model):
    """Inventory part: a module carrier on which a gluing stack is built; one
    row per carrier instance.

    Unlike most part tables it has its own DCA upload flags for attach,
    detach and status uploads (via utilities/dca_upload and the
    accompanying *_dca_logfiles fields).

    Attributes:
        id: Primary key.
        module_carrier_id: Human-readable carrier identifier (String(255),
            not null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Human-readable log of parent assemblies this carrier
            took part in (String, null).
        dca_upload_flag: True after the carrier's DCA (RestHub) upload
            succeeded (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String, null).
        detach_dca_upload_flag: DCA upload state for the detach operation
            (Boolean, not null, default False).
        detach_dca_logfiles: DCA detach upload log output (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Human-readable log of status changes (String, null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "module_carrier").
        sensor_gluing: SensorGluingTable rows built on this carrier
            (back_populates "module_carrier").
    """
    __tablename__ = "ModuleCarrierTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    module_carrier_id: Mapped[str] = mapped_column(String(255), nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    detach_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    detach_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # -------------------- Parent Tables --------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="module_carrier"
    )
    # -------------------- Child Tables --------------------------------
    sensor_gluing = relationship("SensorGluingTable", back_populates="module_carrier")


class SensorTable(db.Model):
    """Inventory part: a silicon sensor; one row per received sensor, the
    root of the sensor pipeline (kapton gluing, HV tail work, HV/IV tests,
    QC).

    Attributes:
        id: Primary key (int); distinct from the human-readable
            ``sensor_id`` label.
        sensor_id: Human-readable sensor identifier string, e.g. the QC
            NAME_LABEL (String(255), not null).
        sensor_position: Position assigned to this sensor (String(255),
            null).
        sensor_orientation: Orientation assigned to this sensor (String(255),
            null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag; True once glued into an assembly (Boolean, not
            null, default False).
        parent_history: Human-readable log of parent steps this sensor took
            part in (String, null).
        dca_upload_flag: DCA (RestHub) upload state for this part
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Human-readable log of status changes (String, null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "sensor").
        workflows: Sensor-pipeline workflow rows for this sensor
            (back_populates "sensor") — one relationship per table:
            kapton_gluing / sensor_hv_tail_bonding /
            sensor_hv_tail_pull_test / sensor_hv_tail_encapsulation /
            iv_cv_qc / hv / iv.
        sensor_gluing_top: SensorGluingTable rows where this sensor is the
            top sensor (``top_sensor_id``, back_populates "top_sensor").
        sensor_gluing_bottom: SensorGluingTable rows where this sensor is
            the bottom sensor (``bottom_sensor_id``).
        v_sensor: Visual-inspection rows for this sensor (VSensorTable,
            back_populates "sensor").
    """
    __tablename__ = "SensorTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields
    sensor_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Type of the sensor
    sensor_position: Mapped[str] = mapped_column(String(255), nullable=True)
    sensor_orientation: Mapped[str] = mapped_column(String(255), nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ----------------------------- Parent Tables ------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="sensor"
    )
    # -------------------------- Child Tables --------------------------------
    kapton_gluing = relationship("KaptonGluingTable", back_populates="sensor")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="sensor"
    )
    sensor_hv_tail_pull_test = relationship(
        "SensorHVTailPullTestTable", back_populates="sensor"
    )
    sensor_hv_tail_encapsulation = relationship(
        "SensorHVTailEncapsulationTable", back_populates="sensor"
    )
    iv_cv_qc = relationship("IVCVQCTable", back_populates="sensor")
    hv = relationship("HVTable", back_populates="sensor")
    iv = relationship("IVTable", back_populates="sensor")
    sensor_gluing_top = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.top_sensor_id]",
        back_populates="top_sensor",
    )
    sensor_gluing_bottom = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.bottom_sensor_id]",
        back_populates="bottom_sensor",
    )
    v_sensor = relationship("VSensorTable", back_populates="sensor")


class FEHTable(db.Model):
    """Inventory part: a Front-End Hybrid (FEH); one row per received FEH,
    mounted left/right on a skeleton (see SkeletonTable.feh_L_id/feh_R_id).

    Attributes:
        id: Primary key (int).
        feh_id: Human-readable FEH identifier (String(255), not null).
        soldered: True after the FEH was soldered (Boolean, not null,
            default False).
        soldered_upload_flag: DCA upload state for the soldering step
            (Boolean, not null, default False).
        soldered_logfiles: Soldering DCA upload log output (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parent assemblies this FEH took part in
            (String, null).
        dca_upload_flag: DCA upload state for this part (Boolean, not null,
            default False).
        dca_logfiles: DCA upload log output (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "feh").
        v_feh: Visual-inspection rows for this FEH (VFEHTable,
            back_populates "feh").
        skeleton_L: Skeleton rows where this FEH is the left FEH
            (``SkeletonTable.feh_L_id``, back_populates "feh_L").
        skeleton_R: Skeleton rows where this FEH is the right FEH
            (``SkeletonTable.feh_R_id``, back_populates "feh_R").
    """
    __tablename__ = "FEHTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    feh_id: Mapped[str] = mapped_column(String(255), nullable=False)
    soldered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    soldered_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    soldered_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ----------------------------------- Parent Tables -----------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="feh"
    )
    # -----------------------------------  Child Tables ------------------------------
    v_feh = relationship("VFEHTable", back_populates="feh")
    skeleton_L = relationship(
        "SkeletonTable", foreign_keys="[SkeletonTable.feh_L_id]", back_populates="feh_L"
    )
    skeleton_R = relationship(
        "SkeletonTable", foreign_keys="[SkeletonTable.feh_R_id]", back_populates="feh_R"
    )


class SEHTable(db.Model):
    """Inventory part: a Sensor End Hybrid (SEH); one row per received SEH,
    mounted centrally on a skeleton (see SkeletonTable.seh_id).

    Attributes:
        id: Primary key (int).
        seh_id: Human-readable SEH identifier (String(255), not null).
        soldered: True after the SEH was soldered (Boolean, not null,
            default False).
        soldered_upload_flag: DCA upload state for the soldering step
            (Boolean, not null, default False).
        soldered_logfiles: Soldering DCA upload log output (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parent assemblies this SEH took part in
            (String, null).
        dca_upload_flag: DCA upload state for this part (Boolean, not null,
            default False).
        dca_logfiles: DCA upload log output (String, null).
        detach_dca_upload_flag: DCA upload state for the detach operation
            (Boolean, not null, default False).
        detach_dca_logfiles: DCA detach upload log output (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "seh").
        v_seh: Visual-inspection rows for this SEH (VSEHTable,
            back_populates "seh").
        skeleton: Skeleton rows using this SEH (back_populates "seh").
    """
    __tablename__ = "SEHTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    seh_id: Mapped[str] = mapped_column(String(255), nullable=False)
    soldered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    soldered_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    soldered_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    detach_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    detach_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ---------------------------- Parent Tables -----------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="seh"
    )
    # ----------------------------- Child Tables ----------------------------------
    v_seh = relationship("VSEHTable", back_populates="seh")
    skeleton = relationship("SkeletonTable", back_populates="seh")


class MainBridgeTable(db.Model):
    """Inventory part: a main bridge joining the two sensors of a module
    stack; one row per received bridge, glued left/right in SensorGluing.

    Attributes:
        id: Primary key (int).
        main_bridge_id: Human-readable bridge identifier (String(255), not
            null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parent assemblies this bridge took part in
            (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "main_bridge").
        sensor_gluing_bridge_R: SensorGluingTable rows where this bridge is
            the right bridge (``main_bridge_R_id``, back_populates
            "main_bridge_R").
        sensor_gluing_bridge_L: SensorGluingTable rows where this bridge is
            the left bridge (``main_bridge_L_id``).
        v_main_bridge: Visual-inspection rows for this bridge
            (VMainBridgeTable, back_populates "main_bridge").
    """
    __tablename__ = "MainBridgeTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    main_bridge_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Name of the main bridge
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------------------- Parent Tables ------------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="main_bridge"
    )
    # ------------------------------- Child Tables -----------------------------------
    sensor_gluing_bridge_R = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.main_bridge_R_id]",
        back_populates="main_bridge_R",
    )
    sensor_gluing_bridge_L = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.main_bridge_L_id]",
        back_populates="main_bridge_L",
    )
    v_main_bridge = relationship("VMainBridgeTable", back_populates="main_bridge")


class StumpBridgeTable(db.Model):
    """Inventory part: a stump bridge connecting a sensor stack to the SEH or
    ground balancer; one row per received bridge, glued in SensorGluing
    (stump_bridge_seh_id / stump_bridge_gb_id).

    Attributes:
        id: Primary key (int).
        stump_bridge_id: Human-readable bridge identifier (String(255), not
            null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parent assemblies this bridge took part in
            (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "stump_bridge").
        sensor_gluing_bridge_seh: SensorGluingTable rows where this bridge
            serves the SEH side (``stump_bridge_seh_id``).
        sensor_gluing_bridge_gb: SensorGluingTable rows where this bridge
            serves the ground balancer side (``stump_bridge_gb_id``).
        v_stump_bridge: Visual-inspection rows for this bridge
            (VStumpBridgeTable, back_populates "stump_bridge").
    """
    __tablename__ = "StumpBridgeTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields
    stump_bridge_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Name of the stump bridge
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------------------- Parent Tables --------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="stump_bridge"
    )
    # ------------------------------- Child Tables ---------------------------------
    sensor_gluing_bridge_seh = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.stump_bridge_seh_id]",
        back_populates="stump_bridge_seh",
    )
    sensor_gluing_bridge_gb = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.stump_bridge_gb_id]",
        back_populates="stump_bridge_gb",
    )
    v_stump_bridge = relationship("VStumpBridgeTable", back_populates="stump_bridge")


class KaptonStripsTable(db.Model):
    """Inventory part: a kapton strip; one row per received strip, used as
    long or short strips in KaptonGluing on top of a sensor.

    Attributes:
        id: Primary key (int).
        kapton_id: Kapton tape identifier (String(255), not null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag (Boolean, not null, default False).
        comment: Free-text note (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "kapton_strips").
        kapton_gluing_long_strips: KaptonGluingTable rows where this strip is
            a long strip (``kapton_long_strips_id``).
        kapton_gluing_short_strips: KaptonGluingTable rows where this strip
            is a short strip (``kapton_short_strips_id``).
    """
    __tablename__ = "KaptonStripsTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    kapton_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Type of Kapton tape
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ----------------------------------- Parent Tables ------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="kapton_strips"
    )
    # ----------------------------------- Child Tables ------------------------------
    kapton_gluing_long_strips = relationship(
        "KaptonGluingTable",
        foreign_keys="[KaptonGluingTable.kapton_long_strips_id]",
        back_populates="kapton_long_strips",
    )
    kapton_gluing_short_strips = relationship(
        "KaptonGluingTable",
        foreign_keys="[KaptonGluingTable.kapton_short_strips_id]",
        back_populates="kapton_short_strips",
    )


class OtherTable(db.Model):
    """Inventory part: catch-all for received items that do not fit a
    dedicated part table; one row per item.

    Attributes:
        id: Primary key (int).
        status: QC status from STATUS_LIST (String(255), null).
        valid: Soft-delete flag (Boolean, not null, default True).
        material_id: Description/identifier of the item (String(255), not
            null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "other").
    """
    __tablename__ = "OtherTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # fields
    material_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Description of the item
    files: Mapped[str] = mapped_column(String, nullable=True)
    # -------------------------------------- Parent Tables ------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="other"
    )


class VTRxTable(db.Model):
    """Inventory part: a VTRx (optical transceiver); one row per received
    VTRx, optionally mounted on a skeleton (see SkeletonTable.vtrx_id).

    Attributes:
        id: Primary key (int).
        vtrx_id: VTRx identifier (String(255), not null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parents this VTRx took part in (String,
            null).
        dca_upload_flag: DCA upload state for this part (Boolean, not null,
            default False).
        dca_logfiles: DCA upload log output (String, null).
        detach_dca_upload_flag: DCA upload state for the detach operation
            (Boolean, not null, default False).
        detach_dca_logfiles: DCA detach upload log output (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "vtrx").
        skeleton: Skeleton rows using this VTRx (back_populates "vtrx").
    """
    __tablename__ = "VTRxTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields ------------------
    vtrx_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Name of the VTRx
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    detach_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    detach_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------------------ Parent Tables ----------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="vtrx"
    )
    # ----------------------------- Child Tables -----------------------------------
    skeleton = relationship("SkeletonTable", back_populates="vtrx")


class GroundBalancerTable(db.Model):
    """Inventory part: a ground balancer; one row per received unit, mounted
    on a skeleton (see SkeletonTable.ground_balancer_id) or joined via a
    stump bridge.

    Attributes:
        id: Primary key (int).
        ground_balancer_id: Ground balancer identifier (String(255), not
            null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        used: Consumed flag (Boolean, not null, default False).
        parent_history: Log of parents this unit took part in (String,
            null).
        detach_dca_upload_flag: DCA upload state for the detach operation
            (Boolean, not null, default False).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "ground_balancer").
        skeleton: Skeleton rows using this ground balancer (back_populates
            "ground_balancer").
    """
    __tablename__ = "GroundBalancerTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    ground_balancer_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Type of ground balancer
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    detach_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ----------------------------  parent tables -------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="ground_balancer"
    )
    # ---------------------------- Child Tables ---------------------------------
    skeleton = relationship("SkeletonTable", back_populates="ground_balancer")


class GlueTable(db.Model):
    """Inventory part: a two-part glue batch; one row per received batch,
    referenced as part A / part B by every gluing workflow table.

    Attributes:
        id: Primary key (int).
        glue_batch_id: Glue batch identifier (String(255), not null).
        expiry_date: Expiry date of the glue (Date, not null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag (Boolean, not null, default False).
        comment: Free-text note (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "glue").
        sensor_gluing_part_A / sensor_gluing_part_B: SensorGluingTable rows
            using this batch as part A / part B (``glue_part_A_id`` /
            ``glue_part_B_id``).
        kapton_gluing_part_A / kapton_gluing_part_B: KaptonGluingTable rows
            using this batch as part A / part B.
        module_encapsulation_part_A / module_encapsulation_part_B:
            ModuleEncapsulationTable rows using this batch as part A /
            part B.
        sensor_hv_tail_encapsulation_part_A / sensor_hv_tail_encapsulation_part_B:
            SensorHVTailEncapsulationTable rows using this batch as part A
            / part B.
        hybrid_gluing_part_A / hybrid_gluing_part_B: HybridGluingTable rows
            using this batch as part A / part B.
    """
    __tablename__ = "GlueTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    glue_batch_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Glue batch id
    expiry_date: Mapped[datetime.date] = mapped_column(
        Date, nullable=False
    )  # Expiry date of the glue
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # ----------------------------------- Parent Tables ----------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="glue"
    )
    # ------------------------------ Child Tables ---------------------------------
    sensor_gluing_part_A = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.glue_part_A_id]",
        back_populates="glue_part_A",
    )
    sensor_gluing_part_B = relationship(
        "SensorGluingTable",
        foreign_keys="[SensorGluingTable.glue_part_B_id]",
        back_populates="glue_part_B",
    )
    kapton_gluing_part_A = relationship(
        "KaptonGluingTable",
        foreign_keys="[KaptonGluingTable.glue_part_A_id]",
        back_populates="glue_part_A",
    )
    kapton_gluing_part_B = relationship(
        "KaptonGluingTable",
        foreign_keys="[KaptonGluingTable.glue_part_B_id]",
        back_populates="glue_part_B",
    )
    module_encapsulation_part_A = relationship(
        "ModuleEncapsulationTable",
        foreign_keys="[ModuleEncapsulationTable.glue_part_A_id]",
        back_populates="glue_part_A",
    )
    module_encapsulation_part_B = relationship(
        "ModuleEncapsulationTable",
        foreign_keys="[ModuleEncapsulationTable.glue_part_B_id]",
        back_populates="glue_part_B",
    )
    sensor_hv_tail_encapsulation_part_A = relationship(
        "SensorHVTailEncapsulationTable",
        foreign_keys="[SensorHVTailEncapsulationTable.glue_part_A_id]",
        back_populates="glue_part_A",
    )
    sensor_hv_tail_encapsulation_part_B = relationship(
        "SensorHVTailEncapsulationTable",
        foreign_keys="[SensorHVTailEncapsulationTable.glue_part_B_id]",
        back_populates="glue_part_B",
    )
    hybrid_gluing_part_A = relationship(
        "HybridGluingTable",
        foreign_keys="[HybridGluingTable.glue_part_A_id]",
        back_populates="glue_part_A",
    )
    hybrid_gluing_part_B = relationship(
        "HybridGluingTable",
        foreign_keys="[HybridGluingTable.glue_part_B_id]",
        back_populates="glue_part_B",
    )


class BondWireTable(db.Model):
    """Inventory part: a spool of bond wire; one row per received spool, used
    by wire bonding and sensor HV tail bonding steps.

    Attributes:
        id: Primary key (int).
        spool_id: Spool identifier (String(255), not null).
        expiry_date: Expiry date of the wire bond material (Date, not
            null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag (Boolean, not null, default False).
        comment: Free-text note (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "bond_wire").
        wire_bonding: WireBondingTable rows that used this spool
            (back_populates "bond_wire").
        sensor_hv_tail_bonding: SensorHVTailBondingTable rows that used this
            spool (back_populates "bond_wire").
    """
    __tablename__ = "BondWireTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    spool_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Spool number for wire bonding
    expiry_date: Mapped[datetime.date] = mapped_column(
        Date, nullable=False
    )  # Expiry date of the wire bond material
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # -------------------- Parent Tables --------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="bond_wire"
    )
    # --------------------- Child Tables --------------------------------
    wire_bonding = relationship("WireBondingTable", back_populates="bond_wire")
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="bond_wire"
    )


class WireBonderWedgeToolTable(db.Model):
    """Inventory part: a wire bonder wedge tool; one row per received tool,
    used by wire bonding and sensor HV tail bonding steps.

    Attributes:
        id: Primary key (int).
        wedge_tool_id: Wedge tool identifier (String(255), not null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag (Boolean, not null, default False).
        comment: Free-text note (String, null).
        files: Attached file paths (String, null).
        material_receiver_common_id: FK to MaterialReceivingCommonTable (not
            null).
        material_receiver_common: Related receiving row (back_populates
            "wire_bonder_wedge_tool").
        wire_bonding: WireBondingTable rows that used this tool
            (back_populates "wire_bonder_wedge_tool").
        sensor_hv_tail_bonding: SensorHVTailBondingTable rows that used this
            tool (back_populates "wire_bonder_wedge_tool").
    """
    __tablename__ = "WireBonderWedgeToolTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    wedge_tool_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Wedge number for wire bonding
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    # -------------------- Parent Tables --------------------------------
    material_receiver_common_id: Mapped[int] = mapped_column(
        ForeignKey("MaterialReceivingCommonTable.id"), nullable=False
    )
    material_receiver_common = relationship(
        "MaterialReceivingCommonTable", back_populates="wire_bonder_wedge_tool"
    )
    # --------------------- Child Tables --------------------------------
    wire_bonding = relationship(
        "WireBondingTable", back_populates="wire_bonder_wedge_tool"
    )
    sensor_hv_tail_bonding = relationship(
        "SensorHVTailBondingTable", back_populates="wire_bonder_wedge_tool"
    )


# ---------------------- Visual Inspection Tables ----------------------------
# foreign key : temp_humi_dew , Datetime , Material Table , Station id ,


class VSensorTable(db.Model):
    """Visual-inspection (V-) record for a sensor; one row per inspection
    performed, storing images and judgement for a SensorTable part.

    Attributes:
        id: Primary key (int).
        files: Inspection image paths (String(2000), null).
        comment: Observations/notes for the inspection (String(4000), null).
        status: Resulting QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "v_sensor").
        user_id: FK to UserTable (not null), the inspector.
        user: Related UserTable row (back_populates "v_sensor").
        sensor_id: FK to SensorTable (not null), the inspected sensor.
        sensor: Related SensorTable row (back_populates "v_sensor").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "v_sensor").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "v_sensor").
    """
    __tablename__ = "VSensorTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields -------------------------------
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Image of the visual inspection result
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # --------------------------- Parent Tables -------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="v_sensor")
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="v_sensor")
    sensor_id: Mapped[int] = mapped_column(
        ForeignKey("SensorTable.id"), nullable=False
    )  # Foreign key to SensorTable
    sensor = relationship("SensorTable", back_populates="v_sensor")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="v_sensor")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="v_sensor")


class VFEHTable(db.Model):
    """Visual-inspection (V-) record for an FEH; one row per inspection
    performed, storing images and judgement for a FEHTable part.

    Attributes:
        id: Primary key (int).
        files: Inspection image paths (String(2000), null).
        comment: Observations/notes for the inspection (String(4000), null).
        status: Resulting QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "v_feh").
        user_id: FK to UserTable (not null), the inspector.
        user: Related UserTable row (back_populates "v_feh").
        feh_id: FK to FEHTable (not null), the inspected FEH.
        feh: Related FEHTable row (back_populates "v_feh").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "v_feh").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates "v_feh").
    """
    __tablename__ = "VFEHTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Image of the visual inspection result
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # --------------------------------- Parent Tables --------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="v_feh")
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="v_feh")
    feh_id: Mapped[int] = mapped_column(ForeignKey("FEHTable.id"), nullable=False)
    feh = relationship("FEHTable", back_populates="v_feh")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="v_feh")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="v_feh")


class VSEHTable(db.Model):
    """Visual-inspection (V-) record for an SEH; one row per inspection
    performed, storing images and judgement for a SEHTable part.

    Attributes:
        id: Primary key (int).
        files: Inspection image paths (String(2000), null).
        comment: Observations/notes for the inspection (String(4000), null).
        status: Resulting QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "v_seh").
        user_id: FK to UserTable (not null), the inspector.
        user: Related UserTable row (back_populates "v_seh").
        seh_id: FK to SEHTable (not null), the inspected SEH.
        seh: Related SEHTable row (back_populates "v_seh").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "v_seh").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates "v_seh").
    """
    __tablename__ = "VSEHTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields ------------
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Image of the visual inspection result
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # -------------------------------- Parent Tables -------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="v_seh")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="v_seh")
    seh_id: Mapped[int] = mapped_column(ForeignKey("SEHTable.id"), nullable=False)
    seh = relationship("SEHTable", back_populates="v_seh")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="v_seh")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="v_seh")


class VMainBridgeTable(db.Model):
    """Visual-inspection (V-) record for a main bridge; one row per
    inspection performed, storing images and judgement for a MainBridgeTable
    part.

    Attributes:
        id: Primary key (int).
        files: Inspection image paths (String(2000), null).
        comment: Observations/notes for the inspection (String(4000), null).
        status: Resulting QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "v_main_bridge").
        user_id: FK to UserTable (not null), the inspector.
        user: Related UserTable row (back_populates "v_main_bridge").
        main_bridge_id: FK to MainBridgeTable (not null), the inspected
            bridge.
        main_bridge: Related MainBridgeTable row (back_populates
            "v_main_bridge").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "v_main_bridge").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "v_main_bridge").
    """
    __tablename__ = "VMainBridgeTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields -----------
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Image of the visual inspection result
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ---------------------- Parent Tables ----------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="v_main_bridge")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="v_main_bridge")
    main_bridge_id: Mapped[int] = mapped_column(
        ForeignKey("MainBridgeTable.id"), nullable=False
    )
    main_bridge = relationship("MainBridgeTable", back_populates="v_main_bridge")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="v_main_bridge")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="v_main_bridge")


class VStumpBridgeTable(db.Model):
    """Visual-inspection (V-) record for a stump bridge; one row per
    inspection performed, storing images and judgement for a
    StumpBridgeTable part.

    Attributes:
        id: Primary key (int).
        files: Inspection image paths (String(2000), null).
        comment: Observations/notes for the inspection (String(4000), null).
        status: Resulting QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "v_stump_bridge").
        user_id: FK to UserTable (not null), the inspector.
        user: Related UserTable row (back_populates "v_stump_bridge").
        stump_bridge_id: FK to StumpBridgeTable (not null), the inspected
            bridge.
        stump_bridge: Related StumpBridgeTable row (back_populates
            "v_stump_bridge").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "v_stump_bridge").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "v_stump_bridge").
    """
    __tablename__ = "VStumpBridgeTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Image of the visual inspection result
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ---------------------------- Parent Tables --------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="v_stump_bridge")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="v_stump_bridge")
    stump_bridge_id: Mapped[int] = mapped_column(
        ForeignKey("StumpBridgeTable.id"), nullable=False
    )
    stump_bridge = relationship("StumpBridgeTable", back_populates="v_stump_bridge")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="v_stump_bridge")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="v_stump_bridge")


# ------------------------- Kapton Gluing Tables ----------------------------
class KaptonGluingTable(db.Model):
    """Workflow table: kapton gluing on a sensor; one row records one gluing
    of long and short kapton strips (from KaptonStripsTable) onto a sensor
    using a two-part glue batch.

    Attributes:
        id: Primary key (int).
        glue_prepared_at: Date/time the glue was mixed (DateTime, not
            null).
        cooling_point: Cooling point reached after gluing (Integer, not
            null).
        files: Image paths of the step result (String(2000), null).
        comment: Free-text note (Text, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "kapton_gluing").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "kapton_gluing").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "kapton_gluing").
        sensor_id: FK to SensorTable (not null), the sensor glued.
        sensor: Related SensorTable row (back_populates "kapton_gluing").
        glue_part_A_id / glue_part_A: FK to GlueTable part A and its
            relationship (back_populates "kapton_gluing_part_A").
        glue_part_B_id / glue_part_B: FK to GlueTable part B and its
            relationship (back_populates "kapton_gluing_part_B").
        kapton_long_strips_id / kapton_long_strips: FK to the long-strip
            KaptonStripsTable row and its relationship.
        kapton_short_strips_id / kapton_short_strips: FK to the short-strip
            KaptonStripsTable row and its relationship.
        jig_id / jig: FK to JigTable used for this step and its
            relationship (back_populates "kapton_gluing").
        station_id / station: FK to StationTable and its relationship
            (back_populates "kapton_gluing").
    """
    __tablename__ = "KaptonGluingTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    glue_prepared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    cooling_point: Mapped[int] = mapped_column(Integer, nullable=False)
    files: Mapped[str] = mapped_column(String(2000), nullable=True)  # Image path or URL
    comment: Mapped[str] = mapped_column(Text, nullable=True)  # Comment field
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    # ---------------------------- Parent Tables ---------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="kapton_gluing")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="kapton_gluing")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="kapton_gluing")

    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=False)
    sensor = relationship("SensorTable", back_populates="kapton_gluing")

    glue_part_A_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_A = relationship(
        "GlueTable",
        foreign_keys=[glue_part_A_id],
        back_populates="kapton_gluing_part_A",
    )

    glue_part_B_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_B = relationship(
        "GlueTable",
        foreign_keys=[glue_part_B_id],
        back_populates="kapton_gluing_part_B",
    )

    kapton_long_strips_id: Mapped[int] = mapped_column(
        ForeignKey("KaptonStripsTable.id"), nullable=False
    )
    kapton_long_strips = relationship(
        "KaptonStripsTable",
        foreign_keys=[kapton_long_strips_id],
        back_populates="kapton_gluing_long_strips",
    )
    kapton_short_strips_id: Mapped[int] = mapped_column(
        ForeignKey("KaptonStripsTable.id"), nullable=False
    )
    kapton_short_strips = relationship(
        "KaptonStripsTable",
        foreign_keys=[kapton_short_strips_id],
        back_populates="kapton_gluing_short_strips",
    )

    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="kapton_gluing")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="kapton_gluing")


class SensorHVTailBondingTable(db.Model):
    """Workflow table: sensor HV tail bonding; one row records the wire
    bonding of a sensor's HV tail, using a bond wire spool and a wedge tool.

    Attributes:
        id: Primary key (int).
        comment: Free-text note (String, null).
        files: Image/upload paths (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "sensor_hv_tail_bonding").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "sensor_hv_tail_bonding").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "sensor_hv_tail_bonding").
        sensor_id: FK to SensorTable (not null), the sensor worked on.
        sensor: Related SensorTable row (back_populates
            "sensor_hv_tail_bonding").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "sensor_hv_tail_bonding").
        bond_wire_id / bond_wire: FK to the BondWireTable spool used and its
            relationship.
        wire_bonder_wedge_tool_id / wire_bonder_wedge_tool: FK to the
            WireBonderWedgeToolTable used and its relationship.
        station_id / station: FK to StationTable and its relationship
            (back_populates "sensor_hv_tail_bonding").
    """
    __tablename__ = "SensorHVTailBondingTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(String, nullable=True)  # Optional image upload
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="sensor_hv_tail_bonding")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="sensor_hv_tail_bonding")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="sensor_hv_tail_bonding"
    )
    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=False)
    sensor = relationship("SensorTable", back_populates="sensor_hv_tail_bonding")
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="sensor_hv_tail_bonding")
    bond_wire_id: Mapped[int] = mapped_column(
        ForeignKey("BondWireTable.id"), nullable=False
    )
    bond_wire = relationship("BondWireTable", back_populates="sensor_hv_tail_bonding")
    wire_bonder_wedge_tool_id: Mapped[int] = mapped_column(
        ForeignKey("WireBonderWedgeToolTable.id"), nullable=False
    )
    wire_bonder_wedge_tool = relationship(
        "WireBonderWedgeToolTable", back_populates="sensor_hv_tail_bonding"
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="sensor_hv_tail_bonding")


class SensorHVTailPullTestTable(db.Model):
    """Workflow table: sensor HV tail pull test; one row records one pull
    test of a bonded sensor HV tail, including the tester's data file.

    Attributes:
        id: Primary key (int).
        comment: Free-text note (String, null).
        files: Image/upload paths (String, null).
        excel_file: Tester's data file (CSV/Excel) path (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "sensor_hv_tail_pull_test").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "sensor_hv_tail_pull_test").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "sensor_hv_tail_pull_test").
        sensor_id: FK to SensorTable (not null), the sensor tested.
        sensor: Related SensorTable row (back_populates
            "sensor_hv_tail_pull_test").
        station_id / station: FK to StationTable and its relationship
            (back_populates "sensor_hv_tail_pull_test").
        jig_id / jig: FK to the JigTable used and its relationship.
    """
    __tablename__ = "SensorHVTailPullTestTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(String, nullable=True)  # Optional image upload
    excel_file: Mapped[str] = mapped_column(
        String, nullable=True
    )  # Optional CSV file upload
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="sensor_hv_tail_pull_test")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="sensor_hv_tail_pull_test")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="sensor_hv_tail_pull_test"
    )
    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=False)
    sensor = relationship("SensorTable", back_populates="sensor_hv_tail_pull_test")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="sensor_hv_tail_pull_test")
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="sensor_hv_tail_pull_test")


class SensorHVTailEncapsulationTable(db.Model):
    """Workflow table: sensor HV tail encapsulation; one row records the
    encapsulation of a bonded sensor HV tail using a two-part glue batch.

    Attributes:
        id: Primary key (int).
        glue_prepared_at: Date/time the glue was mixed (DateTime, not
            null).
        comment: Free-text note (String, null).
        files: Image paths (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "sensor_hv_tail_encapsulation").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "sensor_hv_tail_encapsulation").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "sensor_hv_tail_encapsulation").
        sensor_id: FK to SensorTable (not null), the sensor worked on.
        sensor: Related SensorTable row (back_populates
            "sensor_hv_tail_encapsulation").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "sensor_hv_tail_encapsulation").
        glue_part_A_id / glue_part_A: FK to GlueTable part A and its
            relationship (back_populates
            "sensor_hv_tail_encapsulation_part_A").
        glue_part_B_id / glue_part_B: FK to GlueTable part B and its
            relationship (back_populates
            "sensor_hv_tail_encapsulation_part_B").
        station_id / station: FK to StationTable and its relationship
            (back_populates "sensor_hv_tail_encapsulation").
    """
    __tablename__ = "SensorHVTailEncapsulationTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    glue_prepared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(
        String, nullable=True
    )  # Optional image (path or URL)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # foreigntables ---------------------- Parent Tables ----------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship(
        "DateTimeTable", back_populates="sensor_hv_tail_encapsulation"
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="sensor_hv_tail_encapsulation")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="sensor_hv_tail_encapsulation"
    )
    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=False)
    sensor = relationship("SensorTable", back_populates="sensor_hv_tail_encapsulation")
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="sensor_hv_tail_encapsulation")
    glue_part_A_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_A = relationship(
        "GlueTable",
        foreign_keys=[glue_part_A_id],
        back_populates="sensor_hv_tail_encapsulation_part_A",
    )
    glue_part_B_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_B = relationship(
        "GlueTable",
        foreign_keys=[glue_part_B_id],
        back_populates="sensor_hv_tail_encapsulation_part_B",
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship(
        "StationTable", back_populates="sensor_hv_tail_encapsulation"
    )


# ---------------------------  HV & IV Tables -------------------------------
# Foreign key : temp_dew , datetime , sensor ,  station id
class HVTable(db.Model):
    """Workflow table: sensor-kapton HV isolation test; one row records one
    HV test performed on a sensor (kapton glued), storing the measured HV
    curve as a CSV file.

    Attributes:
        id: Primary key (int).
        hv_csv: Path to the HV measurement CSV (String(1000), null).
        files: Other attached file paths (String(2000), null).
        comment: Free-text note (Text, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "hv").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "hv").
        sensor_id: FK to SensorTable (nullable) — a NULL here allows rows
            not tied to an inventoried sensor.
        sensor: Related SensorTable row (back_populates "hv").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "hv").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates "hv").
    """
    __tablename__ = "HVTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    hv_csv: Mapped[str] = mapped_column(
        String(1000), nullable=True
    )  # Path or URL to HV plot CSV
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path or URL to optional file
    comment: Mapped[str] = mapped_column(Text, nullable=True)  # Comment field
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ----------------------------- Parent Tables ------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="hv")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="hv")

    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=True)
    sensor = relationship("SensorTable", back_populates="hv")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="hv")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="hv")


class IVTable(db.Model):
    """Workflow table: sensor IV test; one row records one current-voltage
    scan of a sensor, storing the measured IV curve CSV. Supports DCA
    uploads (status flags + log output) and an additional DCA comment.

    Attributes:
        id: Primary key (int).
        iv_csv: Path to the IV measurement CSV (String(1000), null).
        files: Other attached file paths (String(2000), null).
        comment: Free-text note (Text, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        dca_comment: Additional DCA-upload note (Text, null).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "iv").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "iv").
        sensor_id: FK to SensorTable (not null), the tested sensor.
        sensor: Related SensorTable row (back_populates "iv").
        station_id: FK to StationTable (not null).
        station: Related StationTable row (back_populates "iv").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates "iv").
    """
    __tablename__ = "IVTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    iv_csv: Mapped[str] = mapped_column(
        String(1000), nullable=True
    )  # Path or URL to HV plot CSV
    files: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path or URL to optional file
    comment: Mapped[str] = mapped_column(Text, nullable=True)  # Comment field
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    dca_comment: Mapped[str] = mapped_column(Text, nullable=True)
    # ----------------------------------- Parent Tables ---------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="iv")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="iv")

    sensor_id: Mapped[int] = mapped_column(ForeignKey("SensorTable.id"), nullable=False)
    sensor = relationship("SensorTable", back_populates="iv")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="iv")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="iv")


# -----------------------Sensor Gluing Tables -------------------------------
# foreign key , Temp , datetime , station id , jig ,
class SensorGluingTable(db.Model):
    """Workflow table: sensor gluing; one row records the gluing of a top
    and bottom sensor (with bridges) into a module stack — the central hub
    of the module pipeline. Subsequent rows (needle metrology, hybrid
    gluing, module final, comments) reference it, and it is also the FK
    target propagation walks for part parents.

    Attributes:
        id: Primary key (int).
        module_id: Human-readable module/stack identifier for this gluing
            (String(1000), not null); distinct from the row id.
        module_spacing: Spacing between sensors; stored via an Integer
            column (not null).
        cooling_point: Cooling point reached after gluing (Integer, not
            null).
        glue_prepared_at: Date/time the glue was mixed (DateTime, not
            null).
        files: Image paths of the step result (String(2000), null).
        comment: Free-text note (Text, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        used: Consumed flag; True once this stack is used downstream
            (Boolean, not null, default False).
        parent_history: Log of parent steps/rows this row belongs to or was
            propagated into (String, null).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "sensor_gluing").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "sensor_gluing").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "sensor_gluing").
        top_sensor_id / top_sensor: FK to the SensorTable row of the top
            sensor and its relationship (back_populates
            "sensor_gluing_top").
        bottom_sensor_id / bottom_sensor: FK to the bottom sensor row and
            its relationship (back_populates "sensor_gluing_bottom").
        main_bridge_R_id / main_bridge_R: FK to the right MainBridgeTable
            row and its relationship (back_populates
            "sensor_gluing_bridge_R").
        main_bridge_L_id / main_bridge_L: FK to the left MainBridgeTable row
            and its relationship (back_populates "sensor_gluing_bridge_L").
        stump_bridge_seh_id / stump_bridge_seh: FK to the SEH-side
            StumpBridgeTable row and its relationship (not null).
        stump_bridge_gb_id / stump_bridge_gb: FK to the ground-balancer-side
            StumpBridgeTable row and its relationship (nullable).
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "sensor_gluing").
        glue_part_A_id / glue_part_A: FK to GlueTable part A and its
            relationship (back_populates "sensor_gluing_part_A").
        glue_part_B_id / glue_part_B: FK to GlueTable part B and its
            relationship (back_populates "sensor_gluing_part_B").
        station_id / station: FK to StationTable and its relationship
            (back_populates "sensor_gluing").
        module_carrier_id / module_carrier: FK to the ModuleCarrierTable the
            stack was built on (nullable) and its relationship
            (back_populates "sensor_gluing").
        child_workflows: Child workflow rows that reference this gluing
            via their ``sensor_gluing_id`` FK — one relationship per
            table: needle_metrology / hybrid_gluing / module_final /
            module_additional_comment.
    """
    __tablename__ = "SensorGluingTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    module_id: Mapped[str] = mapped_column(String(1000), nullable=False)
    module_spacing: Mapped[float] = mapped_column(Integer, nullable=False)
    cooling_point: Mapped[int] = mapped_column(Integer, nullable=False)
    glue_prepared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    files: Mapped[str] = mapped_column(String(2000), nullable=True)  # Image path or URL
    comment: Mapped[str] = mapped_column(Text, nullable=True)  # Comment field
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------------- Parent Tables ------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="sensor_gluing")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="sensor_gluing")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="sensor_gluing")

    top_sensor_id: Mapped[int] = mapped_column(
        ForeignKey("SensorTable.id"), nullable=False
    )
    top_sensor = relationship(
        "SensorTable", foreign_keys=[top_sensor_id], back_populates="sensor_gluing_top"
    )

    bottom_sensor_id: Mapped[int] = mapped_column(
        ForeignKey("SensorTable.id"), nullable=False
    )
    bottom_sensor = relationship(
        "SensorTable",
        foreign_keys=[bottom_sensor_id],
        back_populates="sensor_gluing_bottom",
    )

    main_bridge_R_id: Mapped[int] = mapped_column(
        ForeignKey("MainBridgeTable.id"), nullable=False
    )
    main_bridge_R = relationship(
        "MainBridgeTable",
        foreign_keys=[main_bridge_R_id],
        back_populates="sensor_gluing_bridge_R",
    )
    main_bridge_L_id: Mapped[int] = mapped_column(
        ForeignKey("MainBridgeTable.id"), nullable=False
    )
    main_bridge_L = relationship(
        "MainBridgeTable",
        foreign_keys=[main_bridge_L_id],
        back_populates="sensor_gluing_bridge_L",
    )

    stump_bridge_seh_id: Mapped[int] = mapped_column(
        ForeignKey("StumpBridgeTable.id"), nullable=False
    )
    stump_bridge_seh = relationship(
        "StumpBridgeTable",
        foreign_keys=[stump_bridge_seh_id],
        back_populates="sensor_gluing_bridge_seh",
    )
    stump_bridge_gb_id: Mapped[int] = mapped_column(
        ForeignKey("StumpBridgeTable.id"), nullable=True
    )
    stump_bridge_gb = relationship(
        "StumpBridgeTable",
        foreign_keys=[stump_bridge_gb_id],
        back_populates="sensor_gluing_bridge_gb",
    )

    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="sensor_gluing")

    glue_part_A_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_A = relationship(
        "GlueTable",
        foreign_keys=[glue_part_A_id],
        back_populates="sensor_gluing_part_A",
    )
    glue_part_B_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_B = relationship(
        "GlueTable",
        foreign_keys=[glue_part_B_id],
        back_populates="sensor_gluing_part_B",
    )

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )

    module_carrier_id: Mapped[int] = mapped_column(
        ForeignKey("ModuleCarrierTable.id"), nullable=True
    )
    module_carrier = relationship("ModuleCarrierTable", back_populates="sensor_gluing")

    station = relationship("StationTable", back_populates="sensor_gluing")
    # ------------------------------ Child Tables -----------------------------
    needle_metrology = relationship(
        "NeedleMetrologyTable", back_populates="sensor_gluing"
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="sensor_gluing")
    module_final = relationship("ModuleFinalTable", back_populates="sensor_gluing")
    module_additional_comment = relationship(
        "ModuleAdditionalCommentTable", back_populates="sensor_gluing"
    )


class NeedleMetrologyTable(db.Model):
    """Workflow table: needle metrology; one row records the metrology
    (delta_x/delta_y/rotation) measurement of a glued sensor stack,
    attached to a SensorGluingTable row (orphaned when that FK is later
    cleared).

    Attributes:
        id: Primary key (int).
        user_id: Raw Integer user id (not null); shadowed below by the
            ForeignKey of the same name (see DOCSTRING_QUESTIONS).
        delta_x: X displacement measured (Float, not null).
        delta_y: Y displacement measured (Float, not null).
        rotation: Rotation measured (Float, not null).
        top_csv_file: Metrology CSV path for the top sensor (String, null).
        bottom_csv_file: Metrology CSV path for the bottom sensor (String,
            null).
        files: Image paths (String, null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        dca_comment: Additional DCA-upload note (Text, null).
        user_id (redeclared): FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "needle_metrology").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "needle_metrology").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "needle_metrology").
        sensor_gluing_id: FK to SensorGluingTable (not null), the measured
            stack.
        sensor_gluing: Related SensorGluingTable row (back_populates
            "needle_metrology").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "needle_metrology").
        station_id / station: FK to StationTable and its relationship
            (back_populates "needle_metrology").
    """
    __tablename__ = "NeedleMetrologyTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    delta_x: Mapped[float] = mapped_column(Float, nullable=False)
    delta_y: Mapped[float] = mapped_column(Float, nullable=False)
    rotation: Mapped[float] = mapped_column(Float, nullable=False)
    top_csv_file: Mapped[str] = mapped_column(String, nullable=True)
    bottom_csv_file: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)  # For storing image files
    comment: Mapped[str] = mapped_column(String, nullable=True)  # For storing comments
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    dca_comment: Mapped[str] = mapped_column(Text, nullable=True)
    # --------------------------- Parent Tables -----------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="needle_metrology")

    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="needle_metrology")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="needle_metrology")

    sensor_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("SensorGluingTable.id"), nullable=False
    )
    sensor_gluing = relationship("SensorGluingTable", back_populates="needle_metrology")

    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="needle_metrology")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="needle_metrology")


class SkeletonTable(db.Model):
    """Workflow/part table: skeleton preparation; one row records one
    assembled skeleton (carbon structure holding the hybrids), combining
    jig-based tools with mounted FEH/SEH/VTRx/ground balancer parts.

    Attributes:
        id: Primary key (int).
        skeleton_id: Human-readable skeleton identifier (String, not
            null).
        files: Image paths (String, null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        used: Consumed flag; True once used in hybrid gluing (Boolean, not
            null, default False).
        parent_history: Log of parent steps this skeleton took part in
            (String, null).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "skeleton").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "skeleton").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "skeleton").
        vtrx_id: FK to the mounted VTRxTable part (nullable).
        vtrx: Related VTRxTable row (back_populates "skeleton").
        carrier_id / carrier: FK to the jig acting as skeleton carrier
            (JigTable, not null; back_populates "skeleton_carrier").
        bending_tool_seh_id / bending_tool_seh: FK to the SEH bending-tool
            jig (not null; back_populates "skeleton_bending_tool_seh").
        bending_tool_gb_id / bending_tool_gb: FK to the ground-balancer
            bending-tool jig (not null; back_populates
            "skeleton_bending_tool_gb").
        ground_balancer_id: FK to the mounted GroundBalancerTable part
            (nullable).
        ground_balancer: Related GroundBalancerTable row (back_populates
            "skeleton").
        feh_R_id / feh_R: FK to the right FEHTable part (not null;
            back_populates "skeleton_R").
        feh_L_id / feh_L: FK to the left FEHTable part (not null;
            back_populates "skeleton_L").
        seh_id: FK to the mounted SEHTable part (nullable).
        seh: Related SEHTable row (back_populates "skeleton").
        hybrid_gluing: HybridGluingTable rows built on this skeleton
            (back_populates "skeleton").
        skeleton_test: SkeletonTestTable rows for this skeleton
            (back_populates "skeleton").
    """
    __tablename__ = "SkeletonTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    skeleton_id: Mapped[str] = mapped_column(String, nullable=False)
    files: Mapped[str] = mapped_column(String, nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    # --------------------------------- Parent Tables ---------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="skeleton")

    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="skeleton")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="skeleton")

    vtrx_id: Mapped[int] = mapped_column(ForeignKey("VTRxTable.id"), nullable=True)
    vtrx = relationship("VTRxTable", back_populates="skeleton")

    carrier_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    carrier = relationship(
        "JigTable", foreign_keys=[carrier_id], back_populates="skeleton_carrier"
    )
    bending_tool_seh_id: Mapped[int] = mapped_column(
        ForeignKey("JigTable.id"), nullable=False
    )
    bending_tool_seh = relationship(
        "JigTable",
        foreign_keys=[bending_tool_seh_id],
        back_populates="skeleton_bending_tool_seh",
    )
    bending_tool_gb_id: Mapped[int] = mapped_column(
        ForeignKey("JigTable.id"), nullable=False
    )
    bending_tool_gb = relationship(
        "JigTable",
        foreign_keys=[bending_tool_gb_id],
        back_populates="skeleton_bending_tool_gb",
    )

    ground_balancer_id: Mapped[int] = mapped_column(
        ForeignKey("GroundBalancerTable.id"), nullable=True
    )
    ground_balancer = relationship("GroundBalancerTable", back_populates="skeleton")

    feh_R_id: Mapped[int] = mapped_column(ForeignKey("FEHTable.id"), nullable=False)
    feh_R = relationship(
        "FEHTable", foreign_keys=[feh_R_id], back_populates="skeleton_R"
    )

    feh_L_id: Mapped[int] = mapped_column(ForeignKey("FEHTable.id"), nullable=False)
    feh_L = relationship(
        "FEHTable", foreign_keys=[feh_L_id], back_populates="skeleton_L"
    )

    seh_id: Mapped[int] = mapped_column(ForeignKey("SEHTable.id"), nullable=True)
    seh = relationship("SEHTable", back_populates="skeleton")

    # -------------------- Child Tables ------------------------------
    hybrid_gluing = relationship("HybridGluingTable", back_populates="skeleton")
    skeleton_test = relationship("SkeletonTestTable", back_populates="skeleton")


class SkeletonTestTable(db.Model):
    """Workflow table: skeleton test; one row records one GIPHT test run on
    an assembled skeleton, storing the test configuration files and ROOT
    output.

    Attributes:
        id: Primary key (int).
        gipht_version: GIPHT software version used for the test (String,
            not null).
        lv_yml_file: Low-voltage YML config path (String, null).
        arduino_yml_file: Arduino YML config path (String, null).
        root_file: ROOT output file path (String, null).
        files: Other attached file paths (String, null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "skeleton_test").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "skeleton_test").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "skeleton_test").
        skeleton_id: FK to SkeletonTable (not null), the tested skeleton.
        skeleton: Related SkeletonTable row (back_populates
            "skeleton_test").
        station_id / station: FK to StationTable and its relationship
            (back_populates "skeleton_test").
    """
    __tablename__ = "SkeletonTestTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gipht_version: Mapped[str] = mapped_column(String, nullable=False)
    lv_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    arduino_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    root_file: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # --------------------------------- Parent Tables ---------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="skeleton_test")

    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="skeleton_test")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="skeleton_test")

    skeleton_id: Mapped[int] = mapped_column(
        ForeignKey("SkeletonTable.id"), nullable=False
    )
    skeleton = relationship("SkeletonTable", back_populates="skeleton_test")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="skeleton_test")


class HybridGluingTable(db.Model):
    """Workflow table: hybrid gluing; one row attaches a prepared skeleton
    to a sensor-gluing stack, forming a module — the hub every post-gluing
    module step (wire bonding, pull test, noise test, encapsulation, burnin
    slots) references.

    Attributes:
        id: Primary key (int).
        module_id: Human-readable module identifier (String, not null).
        glue_prepared_at: Date/time the glue was mixed (DateTime, not
            null).
        files: Image paths (String, null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        used: Consumed flag; True once this module moved to a later step
            (Boolean, not null, default False).
        parent_history: Log of parent steps/rows this row belongs to
            (String, null).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "hybrid_gluing").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "hybrid_gluing").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "hybrid_gluing").
        glue_part_A_id / glue_part_A: FK to GlueTable part A and its
            relationship (back_populates "hybrid_gluing_part_A").
        glue_part_B_id / glue_part_B: FK to GlueTable part B and its
            relationship (back_populates "hybrid_gluing_part_B").
        sensor_gluing_id: FK to SensorGluingTable (not null), the stack the
            skeleton is glued onto.
        sensor_gluing: Related SensorGluingTable row (back_populates
            "hybrid_gluing").
        skeleton_id: FK to SkeletonTable (not null), the glued skeleton.
        skeleton: Related SkeletonTable row (back_populates
            "hybrid_gluing").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "hybrid_gluing").
        station_id / station: FK to StationTable and its relationship
            (back_populates "hybrid_gluing").
        module_steps: Post-gluing module-step rows that reference this
            module — one relationship per table: module_encapsulation /
            pull_test / wire_bonding / noise_test /
            ready_for_encapsulation.
        burnin_test_module1L ... burnin_test_module5R: BurninTestTable rows
            where this module occupies burnin slot 1L-5L / 1R-5R
            (separate relationships per slot).
    """
    __tablename__ = "HybridGluingTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    module_id: Mapped[str] = mapped_column(String, nullable=False)
    glue_prepared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    files: Mapped[str] = mapped_column(String, nullable=True)  # Optional image upload
    comment: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parent_history: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------------------- Parent Tables----------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="hybrid_gluing")

    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="hybrid_gluing")

    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="hybrid_gluing")

    glue_part_A_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_A = relationship(
        "GlueTable",
        foreign_keys=[glue_part_A_id],
        back_populates="hybrid_gluing_part_A",
    )
    glue_part_B_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_B = relationship(
        "GlueTable",
        foreign_keys=[glue_part_B_id],
        back_populates="hybrid_gluing_part_B",
    )

    sensor_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("SensorGluingTable.id"), nullable=False
    )
    sensor_gluing = relationship("SensorGluingTable", back_populates="hybrid_gluing")

    skeleton_id: Mapped[int] = mapped_column(
        ForeignKey("SkeletonTable.id"), nullable=False
    )
    skeleton = relationship("SkeletonTable", back_populates="hybrid_gluing")

    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="hybrid_gluing")

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="hybrid_gluing")
    # ------------------------- Child Tables ---------------------------------
    module_encapsulation = relationship(
        "ModuleEncapsulationTable", back_populates="hybrid_gluing"
    )
    pull_test = relationship("PullTestTable", back_populates="hybrid_gluing")
    wire_bonding = relationship("WireBondingTable", back_populates="hybrid_gluing")
    noise_test = relationship("NoiseTestGiphtTable", back_populates="hybrid_gluing")
    ready_for_encapsulation = relationship(
        "ReadyForEncapsulationTable", back_populates="hybrid_gluing"
    )
    burnin_test_module1L = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module1L_id]",
        back_populates="module1L",
    )
    burnin_test_module2L = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module2L_id]",
        back_populates="module2L",
    )
    burnin_test_module3L = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module3L_id]",
        back_populates="module3L",
    )
    burnin_test_module4L = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module4L_id]",
        back_populates="module4L",
    )
    burnin_test_module5L = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module5L_id]",
        back_populates="module5L",
    )
    burnin_test_module1R = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module1R_id]",
        back_populates="module1R",
    )
    burnin_test_module2R = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module2R_id]",
        back_populates="module2R",
    )
    burnin_test_module3R = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module3R_id]",
        back_populates="module3R",
    )
    burnin_test_module4R = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module4R_id]",
        back_populates="module4R",
    )
    burnin_test_module5R = relationship(
        "BurninTestTable",
        foreign_keys="[BurninTestTable.module5R_id]",
        back_populates="module5R",
    )


class WireBondingTable(db.Model):
    """Workflow table: wire bonding; one row records the bonding of a hybrid-
    glued module, using bond wire, wedge tool and top/bottom jigs.

    Attributes:
        id: Primary key (int).
        comment: Free-text note (String, null).
        files: Image/upload paths (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "wire_bonding").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "wire_bonding").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "wire_bonding").
        hybrid_gluing_id: FK to HybridGluingTable (not null), the module
            bonded.
        hybrid_gluing: Related HybridGluingTable row (back_populates
            "wire_bonding").
        top_jig_id / top_jig: FK to the top JigTable used and its
            relationship (back_populates "wire_bonding_top").
        bottom_jig_id / bottom_jig: FK to the bottom JigTable used and its
            relationship (back_populates "wire_bonding_bottom").
        bond_wire_id / bond_wire: FK to the BondWireTable spool used and
            its relationship.
        wire_bonder_wedge_tool_id / wire_bonder_wedge_tool: FK to the
            WireBonderWedgeToolTable used and its relationship.
        station_id / station: FK to StationTable and its relationship
            (back_populates "wire_bonding").
    """
    __tablename__ = "WireBondingTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(String, nullable=True)  # Optional image upload
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="wire_bonding")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="wire_bonding")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="wire_bonding")
    hybrid_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=False
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="wire_bonding")
    top_jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    top_jig = relationship(
        "JigTable", foreign_keys=[top_jig_id], back_populates="wire_bonding_top"
    )
    bottom_jig_id: Mapped[int] = mapped_column(
        ForeignKey("JigTable.id"), nullable=False
    )
    bottom_jig = relationship(
        "JigTable", foreign_keys=[bottom_jig_id], back_populates="wire_bonding_bottom"
    )
    bond_wire_id: Mapped[int] = mapped_column(
        ForeignKey("BondWireTable.id"), nullable=False
    )
    bond_wire = relationship("BondWireTable", back_populates="wire_bonding")
    wire_bonder_wedge_tool_id: Mapped[int] = mapped_column(
        ForeignKey("WireBonderWedgeToolTable.id"), nullable=False
    )
    wire_bonder_wedge_tool = relationship(
        "WireBonderWedgeToolTable", back_populates="wire_bonding"
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="wire_bonding")


class PullTestTable(db.Model):
    """Workflow table: pull test; one row records a pull test of wires for a
    module's quadrant, attaching the tester's data file.

    Attributes:
        id: Primary key (int).
        quadrant: Which module quadrant was tested (String, not null).
        comment: Free-text note (String, null).
        files: Image/upload paths (String, null).
        excel_file: Tester's data file (CSV/Excel) path (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        dca_comment: Additional DCA-upload note (Text, null).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "pull_test").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates "pull_test").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "pull_test").
        hybrid_gluing_id: FK to HybridGluingTable (not null), the module
            tested.
        hybrid_gluing: Related HybridGluingTable row (back_populates
            "pull_test").
        station_id / station: FK to StationTable and its relationship
            (back_populates "pull_test").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "pull_test").
    """
    __tablename__ = "PullTestTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    quadrant: Mapped[str] = mapped_column(String, nullable=False)
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(String, nullable=True)  # Optional image upload
    excel_file: Mapped[str] = mapped_column(
        String, nullable=True
    )  # Optional CSV file upload
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    dca_comment: Mapped[str] = mapped_column(Text, nullable=True)
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="pull_test")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="pull_test")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="pull_test")
    hybrid_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=False
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="pull_test")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="pull_test")
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="pull_test")


class ReadyForEncapsulationTable(db.Model):
    """Workflow table: ready-for-encapsulation marker; one row flags a
    hybrid-glued module as cleared for encapsulation.

    Attributes:
        id: Primary key (int).
        valid: Soft-delete flag (Boolean, not null, default True).
        comment: Free-text note (String, null).
        hybrid_gluing_id: FK to HybridGluingTable (not null), the module
            marked ready.
        hybrid_gluing: Related HybridGluingTable row (back_populates
            "ready_for_encapsulation").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "ready_for_encapsulation").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "ready_for_encapsulation").
    """
    __tablename__ = "ReadyForEncapsulationTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    # ------------------ Parent Tables --------------------------------
    hybrid_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=False
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="ready_for_encapsulation")

    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="ready_for_encapsulation")

    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="ready_for_encapsulation")


class ModuleEncapsulationTable(db.Model):
    """Workflow table: module encapsulation; one row records the
    encapsulation of one side of a hybrid-glued module using a two-part
    glue batch.

    Attributes:
        id: Primary key (int).
        glue_prepared_at: Date/time the glue was mixed (DateTime, not
            null).
        comment: Free-text note (String, null).
        files: Image paths (String, null).
        encapsulation_side: Which module side was encapsulated (String,
            not null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "module_encapsulation").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "module_encapsulation").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "module_encapsulation").
        hybrid_gluing_id: FK to HybridGluingTable (not null), the module
            encapsulated.
        hybrid_gluing: Related HybridGluingTable row (back_populates
            "module_encapsulation").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "module_encapsulation").
        glue_part_A_id / glue_part_A: FK to GlueTable part A and its
            relationship (back_populates "module_encapsulation_part_A").
        glue_part_B_id / glue_part_B: FK to GlueTable part B and its
            relationship (back_populates "module_encapsulation_part_B").
        station_id / station: FK to StationTable and its relationship
            (back_populates "module_encapsulation").
        module_encapsulation_glue_height_test: Glue-height test rows for
            this encapsulation (back_populates "module_encapsulation").
    """
    __tablename__ = "ModuleEncapsulationTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    glue_prepared_at: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(
        String, nullable=True
    )  # Optional image (path or URL)
    encapsulation_side: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ------------------ Parent Tables --------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="module_encapsulation")
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="module_encapsulation")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="module_encapsulation"
    )
    hybrid_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=False
    )
    hybrid_gluing = relationship(
        "HybridGluingTable", back_populates="module_encapsulation"
    )
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship("JigTable", back_populates="module_encapsulation")
    glue_part_A_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_A = relationship(
        "GlueTable",
        foreign_keys=[glue_part_A_id],
        back_populates="module_encapsulation_part_A",
    )
    glue_part_B_id: Mapped[int] = mapped_column(
        ForeignKey("GlueTable.id"), nullable=False
    )
    glue_part_B = relationship(
        "GlueTable",
        foreign_keys=[glue_part_B_id],
        back_populates="module_encapsulation_part_B",
    )
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="module_encapsulation")
    # foreigntables ---------------------- Child Tables ----------------------------
    module_encapsulation_glue_height_test = relationship(
        "ModuleEncapsulationGlueHeightTestTable",
        back_populates="module_encapsulation",
    )


class ModuleEncapsulationGlueHeightTestTable(db.Model):
    """Workflow table: module encapsulation glue height test; one row
    records the glue-height measurement check for one encapsulated module
    side. Supports DCA uploads and status messaging like the other module
    steps.

    Attributes:
        id: Primary key (int).
        comment: Free-text note (String, null).
        files: Image paths (String, null).
        test_side: Module side the test applies to (String, not null).
        test_passed: Whether the glue-height test passed (Boolean, not
            null); no default.
        height_test: Measured height value as a string (String, not null).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "module_encapsulation_glue_height_test").
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates
            "module_encapsulation_glue_height_test").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "module_encapsulation_glue_height_test").
        module_encapsulation_id: FK to ModuleEncapsulationTable (not null),
            the encapsulation checked.
        module_encapsulation: Related ModuleEncapsulationTable row
            (back_populates "module_encapsulation_glue_height_test").
        jig_id / jig: FK to the JigTable used and its relationship
            (back_populates "module_encapsulation_glue_height_test").
    """
    __tablename__ = "ModuleEncapsulationGlueHeightTestTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    files: Mapped[str] = mapped_column(String, nullable=True)
    test_side: Mapped[str] = mapped_column(String, nullable=False)
    test_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    height_test: Mapped[str] = mapped_column(String, nullable=False)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # ------------------ Parent Tables --------------------------------
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship(
        "DateTimeTable", back_populates="module_encapsulation_glue_height_test"
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship(
        "UserTable", back_populates="module_encapsulation_glue_height_test"
    )
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship(
        "TempHumiDewTable", back_populates="module_encapsulation_glue_height_test"
    )
    module_encapsulation_id: Mapped[int] = mapped_column(
        ForeignKey("ModuleEncapsulationTable.id"), nullable=False
    )
    module_encapsulation = relationship(
        "ModuleEncapsulationTable",
        back_populates="module_encapsulation_glue_height_test",
    )
    jig_id: Mapped[int] = mapped_column(ForeignKey("JigTable.id"), nullable=False)
    jig = relationship(
        "JigTable", back_populates="module_encapsulation_glue_height_test"
    )


class NoiseTestGiphtTable(db.Model):
    """Workflow table: noise test (GIPHT); one row records one GIPHT noise
    test run on a hybrid-glued module, storing the test configuration files,
    ROOT output and DCA upload state. Referenced by PotatoTable rows via
    workflow_table="NoiseTestGIPHTTable"/workflow_row.

    Attributes:
        id: Primary key (int).
        arduino_yml_file: Arduino YML config path (String, null).
        hv_yml_file: High-voltage YML config path (String, null).
        lv_yml_file: Low-voltage YML config path (String, null).
        iv_yml_file: IV YML config path (String, null).
        root_file: ROOT output file path (String, null).
        files: Other attached file paths (String, null).
        gipht_version: GIPHT software version used (String, not null).
        run_type: GIPHT run type (String, not null).
        test_type: Test type performed (String(255), not null).
        test_path: Path to the test data directory (String(4000), null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null).
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        dca_comment: Additional DCA-upload note (Text, null).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "noise_test").
        date_time_id: FK to DateTimeTable (not null).
        date_time: Related DateTimeTable row (back_populates
            "noise_test").
        temp_humi_dew_id: FK to TempHumiDewTable (not null).
        temp_humi_dew: Related TempHumiDewTable row (back_populates
            "noise_test").
        hybrid_gluing_id: FK to HybridGluingTable (not null), the module
            tested.
        hybrid_gluing: Related HybridGluingTable row (back_populates
            "noise_test").
        station_id / station: FK to StationTable and its relationship
            (back_populates "noise_test").
    """
    __tablename__ = "NoiseTestGiphtTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    arduino_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    hv_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    lv_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    iv_yml_file: Mapped[str] = mapped_column(String, nullable=True)
    root_file: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    gipht_version: Mapped[str] = mapped_column(String, nullable=False)
    run_type: Mapped[str] = mapped_column(String, nullable=False)
    test_type: Mapped[str] = mapped_column(String(255), nullable=False)
    test_path: Mapped[str] = mapped_column(String(4000), nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    dca_comment: Mapped[str] = mapped_column(Text, nullable=True)
    # Relationship with othertables
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="noise_test")
    date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    date_time = relationship("DateTimeTable", back_populates="noise_test")
    temp_humi_dew_id: Mapped[int] = mapped_column(
        ForeignKey("TempHumiDewTable.id"), nullable=False
    )
    temp_humi_dew = relationship("TempHumiDewTable", back_populates="noise_test")
    hybrid_gluing_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=False
    )
    hybrid_gluing = relationship("HybridGluingTable", back_populates="noise_test")
    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="noise_test")


class ModuleFinalTable(db.Model):
    """Workflow table: module final; one row declares a fully assembled
    module complete, recording its final name and production date. The
    status/status_history pair is declared twice in the class body (kept
    as-is); see DOCSTRING_QUESTIONS-dbtables.md.

    Attributes:
        id: Primary key (int).
        module_name: Final module name (String, not null).
        production_date: Production completion date (Date, not null).
        files: Image/upload paths (String, null).
        comment: Free-text note (String, null).
        status: QC status from STATUS_LIST (String(255), null). Declared
            twice — the second declaration overrides the first in the
            mapper.
        status_history: Log of status changes (String, null). Declared
            twice, like status.
        valid: Soft-delete flag (Boolean, not null, default True).
        dca_upload_flag: DCA (RestHub) upload state for this step
            (Boolean, not null, default False).
        dca_logfiles: DCA upload log output (String(2000), null).
        status_dca_upload_flag: DCA upload state for status uploads
            (Boolean, not null, default False).
        status_dca_logfiles: DCA status upload log output (String, null).
        user_id: FK to UserTable (not null), operator.
        user: Related UserTable row (back_populates "module_final").
        date_time_id: FK to DateTimeTable (not null); declared without a
            Mapped[] annotation.
        date_time: Related DateTimeTable row (back_populates
            "module_final").
        sensor_gluing_id: FK to SensorGluingTable (not null), the module's
            sensor-gluing stack; declared without a Mapped[] annotation.
        sensor_gluing: Related SensorGluingTable row (back_populates
            "module_final").
    """
    __tablename__ = "ModuleFinalTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    module_name: Mapped[str] = mapped_column(String, nullable=False)
    production_date: Mapped[Date] = mapped_column(Date, nullable=False)
    files: Mapped[str] = mapped_column(String, nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    dca_logfiles: Mapped[str] = mapped_column(String(2000), nullable=True)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    status_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    status_dca_logfiles: Mapped[str] = mapped_column(String, nullable=True)
    # Relationship with othertables
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="module_final")
    date_time_id = mapped_column(ForeignKey("DateTimeTable.id"), nullable=False)
    date_time = relationship("DateTimeTable", back_populates="module_final")
    sensor_gluing_id = mapped_column(ForeignKey("SensorGluingTable.id"), nullable=False)
    sensor_gluing = relationship("SensorGluingTable", back_populates="module_final")


class ModuleAdditionalCommentTable(db.Model):
    """Workflow table: module additional comment; one row attaches extra
    remarks or files to a finished module's sensor-gluing stack, after the
    module was finalized.

    Attributes:
        id: Primary key (int).
        comment: Free-text remark (String, null).
        files: Attached file paths (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), operator; declared without a
            Mapped[] annotation.
        user: Related UserTable row (back_populates
            "module_additional_comment").
        date_time_id: FK to DateTimeTable (not null); declared without a
            Mapped[] annotation.
        date_time: Related DateTimeTable row (back_populates
            "module_additional_comment").
        sensor_gluing_id: FK to SensorGluingTable (not null), the module's
            sensor-gluing stack; declared without a Mapped[] annotation.
        sensor_gluing: Related SensorGluingTable row (back_populates
            "module_additional_comment").
    """
    __tablename__ = "ModuleAdditionalCommentTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    files: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Relationship with othertables
    # ------------------ Parent Tables --------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="module_additional_comment")
    date_time_id = mapped_column(ForeignKey("DateTimeTable.id"), nullable=False)
    date_time = relationship(
        "DateTimeTable", back_populates="module_additional_comment"
    )
    sensor_gluing_id = mapped_column(ForeignKey("SensorGluingTable.id"), nullable=False)
    sensor_gluing = relationship(
        "SensorGluingTable", back_populates="module_additional_comment"
    )


class BurninTestTable(db.Model):
    """Workflow table: burn-in test; one row tracks one burn-in run in the
    test box — its lifecycle (start/stop user and timestamps), iteration
    plan and results — with ten module slots (1L-5L, 1R-5R) each holding a
    HybridGluingTable module. Per-slot DCA upload flags track which
    modules' test data was uploaded to CERN. Referenced by PotatoTable rows
    via workflow_table="BurninTestTable"/workflow_row (row = burnin run).

    Attributes:
        id: Primary key (int).
        run: Burn-in run number (Integer, not null).
        run_status: Burn-in run status, e.g. "started"/"stopped" style
            values produced by the start/stop routes (String, not null).
        iteration_plan: Burn-in iteration plan description (String, not
            null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        module1L_dca_upload_flag ... module5R_dca_upload_flag: Per-slot
            DCA upload flags for the ten module slots (Boolean, not null,
            default False each).
        files: Attached file paths (String, null).
        module_placement: Module placement record for the run (String,
            null).
        burnin_box_root_file: Burn-in box ROOT output file path (String,
            null).
        power_supply_root_file: Power-supply ROOT output file path
            (String, null).
        tracker_root_file: Tracker ROOT output file path (String, null).
        tracker_monitor_root_file: Tracker monitor ROOT output file path
            (String, null).
        iteration_list: List of executed iterations (String, null).
        cycle_count: Number of completed cycles (Integer, null).
        comment: Free-text note (String, null).
        run_start_user_id / run_start_user: FK to UserTable (not null), who
            started the run, and its relationship
            (back_populates "run_start_burnin_test").
        run_stop_user_id / run_stop_user: FK to UserTable (nullable), who
            stopped the run, and its relationship
            (back_populates "run_stop_burnin_test"); NULL while the run is
            in progress.
        run_start_date_time_id / run_start_date_time: FK to DateTimeTable
            (not null) for the run start and its relationship.
        run_stop_date_time_id / run_stop_date_time: FK to DateTimeTable
            (nullable) for the run stop and its relationship; NULL while
            the run is in progress.
        module1L_id / module1L (through module5L and 1R-5R): FK to the
            HybridGluingTable module occupying each slot (all nullable) and
            its relationship.
        station_id / station: FK to StationTable (not null) and its
            relationship (back_populates "burnin_test").
    """
    __tablename__ = "BurninTestTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # fields
    run: Mapped[int] = mapped_column(Integer, nullable=False)
    run_status: Mapped[str] = mapped_column(String, nullable=False)
    iteration_plan: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    module1L_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module2L_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module3L_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module4L_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module5L_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module1R_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module2R_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module3R_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module4R_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    module5R_dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    files: Mapped[str] = mapped_column(String, nullable=True)
    module_placement: Mapped[str] = mapped_column(String, nullable=True)
    burnin_box_root_file: Mapped[str] = mapped_column(String, nullable=True)
    power_supply_root_file: Mapped[str] = mapped_column(String, nullable=True)
    tracker_root_file: Mapped[str] = mapped_column(String, nullable=True)
    tracker_monitor_root_file: Mapped[str] = mapped_column(String, nullable=True)
    iteration_list: Mapped[str] = mapped_column(String, nullable=True)
    cycle_count: Mapped[int] = mapped_column(Integer, nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)  # Optional comment
    # ------------------------ Parent Tables -------------------------------

    run_start_user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"),
                                                   nullable=False)

    run_start_user = relationship(
        "UserTable",
        foreign_keys=[run_start_user_id],
        back_populates="run_start_burnin_test",
    )

    run_stop_user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"),
                                                  nullable=True)

    run_stop_user = relationship(
        "UserTable",
        foreign_keys=[run_stop_user_id],
        back_populates="run_stop_burnin_test",
    )

    run_start_date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=False
    )
    run_start_date_time = relationship(
        "DateTimeTable",
        foreign_keys=[run_start_date_time_id],
        back_populates="run_start_burnin_test",
    )

    run_stop_date_time_id: Mapped[int] = mapped_column(
        ForeignKey("DateTimeTable.id"), nullable=True
    )
    run_stop_date_time = relationship(
        "DateTimeTable",
        foreign_keys=[run_stop_date_time_id],
        back_populates="run_stop_burnin_test",
    )

    module1L_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module1L = relationship(
        "HybridGluingTable",
        foreign_keys=[module1L_id],
        back_populates="burnin_test_module1L",
    )

    module2L_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module2L = relationship(
        "HybridGluingTable",
        foreign_keys=[module2L_id],
        back_populates="burnin_test_module2L",
    )

    module3L_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module3L = relationship(
        "HybridGluingTable",
        foreign_keys=[module3L_id],
        back_populates="burnin_test_module3L",
    )

    module4L_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module4L = relationship(
        "HybridGluingTable",
        foreign_keys=[module4L_id],
        back_populates="burnin_test_module4L",
    )

    module5L_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module5L = relationship(
        "HybridGluingTable",
        foreign_keys=[module5L_id],
        back_populates="burnin_test_module5L",
    )

    module1R_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module1R = relationship(
        "HybridGluingTable",
        foreign_keys=[module1R_id],
        back_populates="burnin_test_module1R",
    )

    module2R_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module2R = relationship(
        "HybridGluingTable",
        foreign_keys=[module2R_id],
        back_populates="burnin_test_module2R",
    )

    module3R_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module3R = relationship(
        "HybridGluingTable",
        foreign_keys=[module3R_id],
        back_populates="burnin_test_module3R",
    )

    module4R_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module4R = relationship(
        "HybridGluingTable",
        foreign_keys=[module4R_id],
        back_populates="burnin_test_module4R",
    )

    module5R_id: Mapped[int] = mapped_column(
        ForeignKey("HybridGluingTable.id"), nullable=True
    )
    module5R = relationship(
        "HybridGluingTable",
        foreign_keys=[module5R_id],
        back_populates="burnin_test_module5R",
    )

    station_id: Mapped[int] = mapped_column(
        ForeignKey("StationTable.id"), nullable=False
    )
    station = relationship("StationTable", back_populates="burnin_test")


class IVCVQCTable(db.Model):
    """QA/QC result set for one sensor from one batch QC download (the
    sensor QC pipeline, distinct from the workshop IVTable/HVTable steps);
    one row per sensor per batch, holding the pulled VQC/SQC IV and CV
    curves, assembly-site IV, depletion voltage and visual-inspection
    image paths. Populated by the batch_sensor_qc pipeline.

    Attributes:
        id: Primary key (int).
        batch_id: BATCH_NUMBER this QC data was pulled for (String(255),
            not null).
        sensor_label: Raw sensor NAME_LABEL string (e.g.
            "48252_002_2-S_MAIN0"); kept separate from the integer
            ``sensor_id`` FK below because this is the human-readable key
            used to look the FK up (String(255), not null).
        received_time: p1120.RECORD_LASTUPDATE_USER for this sensor
            (String(255), null).
        vqc_csv_path: Path to the <sensor>_VQC_IV.csv file (String(2000),
            null).
        sqc_csv_path: Path to the <sensor>_SQC_IV.csv file (String(2000),
            null).
        iv_plot_path: Path to the combined VQC+SQC IV plot,
            <sensor>_IV.png (String(2000), null).
        VQC_MAX_VOL / VQC_MAX_CURRENT: Maximum voltage/current of the VQC
            IV curve (Float, null).
        SQC_MAX_VOL / SQC_MAX_CURRENT: Maximum voltage/current of the SQC
            IV curve (Float, null).
        vqc_cv_path / sqc_cv_path: Paths to the <sensor>_VQC_CV.csv and
            <sensor>_SQC_CV.csv files (String(2000), null).
        cv_plots_path: Path to the combined CV plot, <sensor>_CV.png
            (String(2000), null).
        assembly_iv_csv: Path to the assembly-site IV test CSV
            (String(2000), null).
        assembly_I_max / assembly_V_max: Max current/voltage of the
            assembly-site IV test (Float, null).
        Depletion_voltage: Sensor depletion voltage, c3960 (Float, null).
        sensor_visuals: Comma-separated visual-inspection image paths
            (String(4000), null).
        comment: Additional comments or notes (String(4000), null).
        status: QC status from STATUS_LIST (String(255), null).
        status_history: Log of status changes (String, null).
        valid: Soft-delete flag (Boolean, not null, default True).
        user_id: FK to UserTable (not null), who pulled/imported the QC
            data.
        user: Related UserTable row (back_populates "iv_cv_qc").
        sensor_id: FK to SensorTable (not null), the sensor this QC data
            belongs to.
        sensor: Related SensorTable row (back_populates "iv_cv_qc").
    """
    __tablename__ = "IVCVQCTable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Fields -------------------------------
    batch_id: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # BATCH_NUMBER this QC run was pulled for
    sensor_label: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # Raw sensor NAME_LABEL string (e.g. "48252_002_2-S_MAIN0"), as returned
    # by process_batch()'s "sensor_id" key. Kept separate from the sensor_id FK
    # below, which points at SensorTable.id (an integer) — this column is the
    # human-readable label used to look that FK up in the first place.
    received_time: Mapped[str] = mapped_column(
        String(255), nullable=True
    )  # p1120.RECORD_LASTUPDATE_USER for this sensor

    # ---- IV (c1700) ----
    vqc_csv_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to <sensor>_VQC_IV.csv
    sqc_csv_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to <sensor>_SQC_IV.csv
    iv_plot_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to combined VQC+SQC IV plot (<sensor>_IV.png)
    VQC_MAX_VOL: Mapped[float] = mapped_column(Float, nullable=True)
    VQC_MAX_CURRENT: Mapped[float] = mapped_column(Float, nullable=True)
    SQC_MAX_VOL: Mapped[float] = mapped_column(Float, nullable=True)
    SQC_MAX_CURRENT: Mapped[float] = mapped_column(Float, nullable=True)

    # ---- CV (c1720) ----
    vqc_cv_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to <sensor>_VQC_CV.csv
    sqc_cv_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to <sensor>_SQC_CV.csv
    cv_plots_path: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to combined VQC+SQC CV plot (<sensor>_CV.png)

    # ---- Assembly-site IV (separate from VQC/SQC IV above) ----
    assembly_iv_csv: Mapped[str] = mapped_column(
        String(2000), nullable=True
    )  # Path to the assembly-site IV test CSV
    assembly_I_max: Mapped[float] = mapped_column(Float, nullable=True)
    assembly_V_max: Mapped[float] = mapped_column(Float, nullable=True)

    # ---- Depletion voltage (c3960) ----
    Depletion_voltage: Mapped[float] = mapped_column(Float, nullable=True)

    # ---- Visual inspection ----
    sensor_visuals: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Comma-separated list of visual inspection image paths

    # ---- Housekeeping (same convention as VSensorTable) ----
    comment: Mapped[str] = mapped_column(
        String(4000), nullable=True
    )  # Any additional comments or notes
    status: Mapped[str] = mapped_column(String(255), nullable=True)
    status_history: Mapped[str] = mapped_column(String, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # --------------------------- Parent Tables -------------------------------
    user_id: Mapped[int] = mapped_column(ForeignKey("UserTable.id"), nullable=False)
    user = relationship("UserTable", back_populates="iv_cv_qc")
    sensor_id: Mapped[int] = mapped_column(
        ForeignKey("SensorTable.id"), nullable=False
    )  # Foreign key to SensorTable
    sensor = relationship("SensorTable", back_populates="iv_cv_qc")

class PotatoTable(db.Model):
    """Raw QC grading result ("potato") for one module test — one row per
    graded PH2ACF test run. Loose-leaf staging table: instead of FK columns
    it stores workflow_table ("BurninTestTable" or
    "NoiseTestGIPHTTable") plus workflow_row, the PK of the associated
    workflow row; no DB-level relationship is declared. Consumed by burn-in
    QC matching and card pull-down flows during module inspection.

    Attributes:
        id: Primary key (int).
        module_name: Module identifier the potato grade belongs to
            (String, not null).
        working_datetime: Date/time of the graded test run (DateTime,
            not null).
        temperature: Test temperature (Integer, not null).
        test_type: Test type of the graded run (String, not null).
        ph2acf_version: PH2ACF software version used (String, not null).
        run_type: Run type (String, not null).
        analysis_version: Analysis software version (String, not null).
        grader_version: Grader software version (String, not null).
        grade: Single-character module grade (String(1), not null).
        status: Grading status (String, not null); not the STATUS_LIST
            workflow status — values come from the potato-grading process.
        valid: Soft-delete flag (Boolean, not null, default True).
        problem_type: Problem classification found by the grader (String,
            null).
        comment: Free-text note (String, null).
        dca_upload_flag: DCA (RestHub) upload state; nullable here,
            allowing NULL-unset semantics unlike other tables (Boolean,
            nullable).
        workflow_table: Name of the workflow table this potato maps to —
            "BurninTestTable" or "NoiseTestGIPHTTable" (String, null).
        workflow_row: PK (id) of the row within workflow_table this
            potato belongs to (Integer, null).
    """
    __tablename__ = "PotatoTable"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    module_name: Mapped[str] = mapped_column(String, nullable=False)
    working_datetime: Mapped[datetime.datetime] = mapped_column(
        DateTime, nullable=False
    )
    temperature: Mapped[int] = mapped_column(Integer, nullable=False)
    test_type: Mapped[str] = mapped_column(String, nullable=False)
    ph2acf_version: Mapped[str] = mapped_column(String, nullable=False)
    run_type: Mapped[str] = mapped_column(String, nullable=False)
    analysis_version: Mapped[str] = mapped_column(String, nullable=False)
    grader_version: Mapped[str] = mapped_column(String, nullable=False)
    grade: Mapped[str] = mapped_column(String(1), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    problem_type: Mapped[str] = mapped_column(String, nullable=True)
    comment: Mapped[str] = mapped_column(String, nullable=True)
    dca_upload_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=True
    )
    workflow_table: Mapped[str] = mapped_column(String, nullable=True)
    workflow_row: Mapped[int] = mapped_column(Integer, nullable=True)
