"""WTForms form classes backing the NISER Tracker web application.

Every HTML data-entry page of the app renders one of the ``FlaskForm``
classes defined here.  The workflow-step forms are posted to the
``GET/POST /add_data`` route in ``app.py``, which picks the form from
the ``workflow_name`` query argument; the hidden command-line (CLI)
variants have their own ``/CLI_*`` endpoints where part IDs are typed
as strings instead of selected from a dropdown; the remaining forms
(station creation, visual inspection, burn-in test stop, entry edit,
status update, bulk detach) are served by dedicated URL endpoints.

Conventions shared by most workflow-step forms:

* ``temp``/``humidity`` label their units inline (degrees Celsius and
  percent relative humidity); ``working_datetime`` is parsed with the
  ``%Y-%m-%dT%H:%M`` format string.
* ``submit`` ("Save") persists the step and ``view`` ("View") skips
  saving and redirects to the workflow viewer page instead.
* SelectField choices are usually not declared here in the class body;
  each consuming route in ``app.py`` populates ``form.<field>.choices``
  from database tables (e.g. only unused/valid parts are offered).
* Optional uploads use ``MultipleFileField`` with no ``DataRequired``
  validator; uploaded files are stored under ``DATABASE/UPLOADS``.
"""

from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed, MultipleFileField
from wtforms import (
    Form,
    DecimalField,
    IntegerField,
    StringField,
    SubmitField,
    PasswordField,
    FileField,
    DateField,
    BooleanField,
    SelectField,
    DateTimeLocalField,
    FormField,
    FloatField,
    FieldList,
    TextAreaField,
)
from wtforms.validators import DataRequired, URL, Optional
from flask_ckeditor import CKEditorField

"""
This is the py file for making forms , it is based on wtforms module so visit the website to learn more about this module like fields , FileField etc
"""


# ----------------------- Authentication form ends --------------------------->
# --------------------------stations Form start ----------------------------->
# create Station Add forms
class AddStationForm(FlaskForm):
    """Collects details of a new measurement station.

    Used by the ``GET/POST /station_form`` route (``show_form()`` in
    ``app.py``), which fills ``station_location`` choices with the
    literal list ``["", "CR013", "CR220-big", "CR220-small"]`` and, on
    valid submit, stores the station via ``save_station_to_db`` before
    redirecting to the stations page.

    ``station_created_at`` parses with ``%Y-%m-%dT%H:%M`` and carries
    no validator, so it may be left empty.
    """

    station_name = StringField("Station Name", validators=[DataRequired()])
    station_img = FileField("Upload the Station Image", validators=[DataRequired()])

    station_created_at = DateTimeLocalField("Created At", format="%Y-%m-%dT%H:%M")
    station_location = SelectField("Station Location", validators=[DataRequired()])
    station_remarks = TextAreaField("Remarks")
    submit = SubmitField("Save Station")

    # Link to the User table via the `username` field
    # operator: Mapped[str] = mapped_column(String(100), ForeignKey("Users.username"), nullable=False)


# -------------------------- stations Form End -------------------------------->


# ---------------------- Visual Inspection Form Start(workflow ) --------------------------------------
# VisualInspectionForm done


class SensorVisualForm(FlaskForm):
    """Records the incoming visual inspection of a sensor part.

    Served as a generic visual-inspection form: the ``GET/POST
    /visual_inspection_data`` route (``visual_inspection_data()`` in
    ``app.py``) picks this class from
    ``FORM_MAPPING_VISUAL_INSPECTION`` when the ``material_type`` query
    argument is ``sensor_visual``, and populates the choices of
    ``material_id`` and ``station`` from the Sensor and Station tables
    before rendering ``visual_inspection.html``.

    At least one inspection image must be uploaded via ``multi_file``;
    ``comment`` is optional.
    """

    material_id = SelectField("Sensor ID", validators=[DataRequired()])
    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    station = SelectField("Station", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    multi_file = MultipleFileField(
        "Upload Files", validators=[DataRequired()]
    )  # compulsary
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class FEHVisualForm(FlaskForm):
    """Records the incoming visual inspection of a front-end hybrid (FEH).

    The ``GET/POST /visual_inspection_data`` route in ``app.py`` picks
    this class from ``FORM_MAPPING_VISUAL_INSPECTION`` when
    ``material_type`` is ``FEH_visual`` and fills the choices of
    ``material_id`` (FEH IDs) and ``station`` from the database.

    At least one inspection image must be attached via ``multi_file``;
    the comment field is optional.
    """

    material_id = SelectField("FEH ID", validators=[DataRequired()])
    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    station = SelectField("Station", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    multi_file = MultipleFileField(
        "Upload Image", validators=[DataRequired()]
    )  # compulsary
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SEHVisualForm(FlaskForm):
    """Records the incoming visual inspection of a service hybrid (SEH).

    The ``GET/POST /visual_inspection_data`` route in ``app.py`` picks
    this class from ``FORM_MAPPING_VISUAL_INSPECTION`` when
    ``material_type`` is ``SEH_visual`` and fills the choices of
    ``material_id`` (SEH IDs) and ``station`` from the database.

    At least one inspection image must be attached via ``multi_file``;
    the comment field is optional.
    """

    material_id = SelectField("SEH ID", validators=[DataRequired()])
    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    station = SelectField("Station", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    multi_file = MultipleFileField(
        "Upload Image", validators=[DataRequired()]
    )  # compulsary
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class MainBridgeVisualForm(FlaskForm):
    """Records the incoming visual inspection of a main bridge.

    The ``GET/POST /visual_inspection_data`` route in ``app.py`` picks
    this class from ``FORM_MAPPING_VISUAL_INSPECTION`` when
    ``material_type`` is ``main_bridge_visual`` and fills the choices
    of ``material_id`` (main-bridge IDs) and ``station`` from the
    database.

    At least one inspection image must be attached via ``multi_file``;
    the comment field is optional.
    """

    material_id = SelectField("Main Bridge ID", validators=[DataRequired()])
    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    station = SelectField("Station", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    multi_file = MultipleFileField(
        "Upload Image", validators=[DataRequired()]
    )  # compulsary
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class StumpBridgeVisualForm(FlaskForm):
    """Records the incoming visual inspection of a stump bridge.

    The ``GET/POST /visual_inspection_data`` route in ``app.py`` picks
    this class from ``FORM_MAPPING_VISUAL_INSPECTION`` when
    ``material_type`` is ``stump_bridge_visual`` and fills the choices
    of ``material_id`` (stump-bridge IDs) and ``station`` from the
    database.

    At least one inspection image must be attached via ``multi_file``;
    the comment field is optional.
    """

    material_id = SelectField("Stump Bridge ID", validators=[DataRequired()])
    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    station = SelectField("Station", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    multi_file = MultipleFileField(
        "Upload Image", validators=[DataRequired()]
    )  # compulsary
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


# <-------------------------- Kapton Gluing Form (workflow ) ------------------------------------


class KaptonGluing(FlaskForm):
    """Records the Kapton-gluing assembly step on a sensor.

    Posted to ``GET/POST /add_data`` when the ``workflow_name`` query
    argument is ``"Kapton Gluing"``. The route pre-populates the
    choices: only unused/valid sensors, Kapton long/short strips,
    Polytec 601 part-A/part-B glue batches (both compulsory), ``kgf``
    jigs and glue-dispenser stations are offered; ``sensor_position`` offers
    ``Top``/``Bottom`` and ``sensor_orientation`` offers
    ``Rotated``/``Not Rotated``.

    Temperature is in degrees Celsius and humidity in percent. Uploads
    via ``files`` and the comment are optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid, unused sensors not already used in a valid Kapton "
            "Gluing entry are listed."
        ),
        "kapton_long_strips": (
            "Only valid, unused Kapton strips whose ID contains kapton_long "
            "are listed."
        ),
        "kapton_short_strips": (
            "Only valid, unused Kapton strips whose ID contains kapton_short "
            "are listed."
        ),
        "part_A_batch_no": (
            "Only valid, unused Polytec 601 part-A batches are listed."
        ),
        "part_B_batch_no": (
            "Only valid, unused Polytec 601 part-B batches are listed."
        ),
        "jig_id": "Only valid, unused jigs whose name contains kgf are listed.",
        "station": "Only valid, active glue-dispenser stations are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    sensor_position = SelectField("Sensor Position", validators=[DataRequired()])
    sensor_orientation = SelectField("Sensor Orientation", validators=[DataRequired()])
    cooling_point = SelectField("Cooling Point", validators=[DataRequired()])
    part_A_batch_no = SelectField(
        "Polytec 601 partA / Batch No :", validators=[DataRequired()]
    )
    part_B_batch_no = SelectField(
        "Polytec 601 partB / Batch No :", validators=[DataRequired()]
    )
    glue_prepared_at = DateTimeLocalField(
        "Glue Prepared At", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    kapton_long_strips = SelectField("Kapton Long Strips", validators=[DataRequired()])
    kapton_short_strips = SelectField(
        "Kapton Short Strips", validators=[DataRequired()]
    )
    jig_id = SelectField("Select Jig No.", validators=[DataRequired()])
    station = SelectField("Station ID", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


# ------------------------------Kapton Gluing End Form --------------------------------->


class SensorHVTailBondingForm(FlaskForm):
    """Records the HV-tail wire-bonding step on a Kapton-glued sensor.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor HV Tail Bonding"``. The route fills the choices for
    ``sensor_id`` (sensors that have completed Kapton gluing), the jig,
    bond-wire and wire-bonder wedge-tool IDs, and the station.

    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid, unused sensors with a valid Kapton Gluing entry and "
            "no valid HV tail bonding entry are listed."
        ),
        "jig_id": "Only valid, unused jigs whose name contains wbtf are listed.",
        "bond_wire_id": "Only valid, unused bond wire spools are listed.",
        "wire_bonder_wedge_tool_id": (
            "Only valid, unused wire-bonder wedge tools are listed."
        ),
        "station_id": "Only valid, active wire-bonder stations are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    bond_wire_id = SelectField("Bond Wire ID", validators=[DataRequired()])
    wire_bonder_wedge_tool_id = SelectField(
        "Wire Bonder Wedge Tool ID", validators=[DataRequired()]
    )
    station_id = SelectField("Station ID", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SensorHVTailPullTestForm(FlaskForm):
    """Records the pull test performed on bonded HV tails.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor HV Tail Pull Test"``. The route fills the choices for
    ``sensor_id`` (HV-tail-bonded sensors), the station, the jig, and
    expects the pull-test results as an uploaded CSV/Excel file in
    ``excel_file``.

    Temperature is in degrees Celsius and humidity in percent; extra
    uploads and the comment are optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid, unused sensors with a valid HV tail bonding entry "
            "are listed."
        ),
        "station_id": "Only valid, active pull-test stations are listed.",
        "jig_id": "Only valid, unused jigs whose name contains wbtf are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    jig_id = SelectField("Jig", validators=[DataRequired()])
    excel_file = FileField("Upload CSV/excel", validators=[DataRequired()])
    multi_file = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SensorHVTailEncapsulationForm(FlaskForm):
    """Records the encapsulation step of an HV-tail-bonded sensor.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor HV Tail Encapsulation"``. The route fills the choices for
    ``sensor_id`` (sensors with completed HV-tail bonding or pull
    test), glue part A/B IDs, the jig and the station.

    ``glue_prepared_at`` captures when the two glue parts were mixed.
    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid, unused sensors with a valid HV tail bonding entry "
            "and no valid encapsulation entry are listed."
        ),
        "jig_id": "Only valid, unused jigs whose name contains wbtf are listed.",
        "glue_part_A_id": ("Only valid, unused Sylgard 186 part-A batches are listed."),
        "glue_part_B_id": ("Only valid, unused Sylgard 186 part-B batches are listed."),
        "station_id": "Only valid, active glue-dispenser stations are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    glue_part_A_id = SelectField("Glue Part A ID", validators=[DataRequired()])
    glue_part_B_id = SelectField("Glue Part B ID", validators=[DataRequired()])
    glue_prepared_at = DateTimeLocalField(
        "Glue Prepared At", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    station_id = SelectField("Station ID", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


# ------------------------------ HVIV Form (WorkFlow)------------------------------------->
class SensorKaptonHVIsolationTest(FlaskForm):
    """Records the sensor-Kapton HV-isolation test in a probe station.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor-Kapton HV Isolation Test"``. The route restricts
    ``sensor_id`` to encapsulated sensors and ``station_id`` to
    ``probe_station`` stations.

    ``temp``/``humidity`` measure conditions inside the probe station
    (degrees Celsius / percent). The HV scan data must be uploaded as
    a CSV file in ``hv_csv``; extra uploads and the comment are
    optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid sensors with a valid HV tail encapsulation that are "
            "not top or bottom sensors of a finalized module are listed."
        ),
        "station_id": "Only valid, active probe stations are listed.",
    }

    temp = FloatField(
        "Temperature (°C) Inside Probe Station", validators=[DataRequired()]
    )
    humidity = FloatField(
        "Humidity (%) Inside Probe Station", validators=[DataRequired()]
    )
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    hv_csv = FileField("HV CSV", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SensorKaptonHVIsolationTestCLI(FlaskForm):
    """CLI variant of :class:`SensorKaptonHVIsolationTest`.

    Served by the ``GET/POST /CLI_HV_form`` route (``CLI_HV_form()`` in
    ``app.py``, hidden from the GUI menu). Instead of SelectFields, the
    sensor and station are entered as free-form strings, which
    ``get_dict_hv_form_cli`` resolves against the database; an unknown
    name raises ``ValueError``. Note the route accepts a single ID per
    submission here, not a comma-separated list.

    The HV scan CSV upload and environmental fields are the same as in
    the non-CLI form.
    """

    temp = FloatField(
        "Temperature (°C) Inside Probe Station", validators=[DataRequired()]
    )
    humidity = FloatField(
        "Humidity (%) Inside Probe Station", validators=[DataRequired()]
    )
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = StringField("Sensor ID", validators=[DataRequired()])
    station_id = StringField("Station ID", validators=[DataRequired()])
    hv_csv = FileField("HV CSV", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SensorIVTest(FlaskForm):
    """Records the sensor IV test performed in a probe station.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor IV Test"``. The route restricts ``sensor_id`` to sensors
    that cleared HV-tail encapsulation and ``station_id`` to
    ``probe_station`` stations.

    ``temp``/``humidity`` measure conditions inside the probe station
    (degrees Celsius / percent). The IV scan data must be uploaded as
    a CSV file in ``iv_csv``; extra uploads and the comment are
    optional.
    """

    filter_help = {
        "sensor_id": (
            "Only valid sensors with a valid HV tail encapsulation that are "
            "not top or bottom sensors of a finalized module are listed."
        ),
        "station_id": "Only valid, active probe stations are listed.",
    }

    temp = FloatField(
        "Temperature (°C) Inside Probe Station", validators=[DataRequired()]
    )
    humidity = FloatField(
        "Humidity (%) Inside Probe Station", validators=[DataRequired()]
    )
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = SelectField("Sensor ID", validators=[DataRequired()])
    station_id = SelectField("Station", validators=[DataRequired()])
    iv_csv = FileField("IV CSV", validators=[DataRequired()])
    # upload csv

    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SensorIVTestCLI(FlaskForm):
    """CLI variant of :class:`SensorIVTest`.

    Served by the ``GET/POST /CLI_IV_form`` route (``CLI_IV_form()`` in
    ``app.py``, hidden from the GUI menu). Instead of SelectFields, the
    sensor and station are entered as free-form strings, which
    ``get_dict_iv_form_cli`` resolves against the database; an unknown
    name raises ``ValueError``. Note the route accepts a single ID per
    submission here, not a comma-separated list.

    The IV CSV upload and other fields are the same as in the non-CLI
    form.
    """

    temp = FloatField(
        "Temperature (°C) Inside Probe Station", validators=[DataRequired()]
    )
    humidity = FloatField(
        "Humidity (%) Inside Probe Station", validators=[DataRequired()]
    )
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_id = StringField("Sensor ID", validators=[DataRequired()])
    station_id = StringField("Station ID", validators=[DataRequired()])
    iv_csv = FileField("IV CSV", validators=[DataRequired()])
    # upload csv

    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


# ---------------------  HVIV form End------------------------------------------------>


class SensorGluing(FlaskForm):
    """Records the sensor-gluing step that assembles sensors into a module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Sensor Gluing"``. The route fills the choices for station, jig,
    top/bottom sensors (only non-encapsulated, valid ones), module
    carrier, both main bridges and the SEH-side stump bridge; the
    GB-side stump bridge is optional. ``module_id`` is a plain
    StringField whose entered name must match the
    ``2S_18_C_NIS-1XXXX`` convention, and ``module_spacing`` offers
    only ``1.8mm`` while ``cooling_point`` offers ``5`` or ``6``.

    ``glue_prepared_at``/``part_A_batch_no``/``part_B_batch_no`` track
    the Polytec TC437 glue; both batch fields are compulsory. Temperature
    is in degrees Celsius and humidity in percent; uploads and the comment
    are optional.
    """

    filter_help = {
        "part_A_batch_no": (
            "Only valid, unused Polytec TC437 part-A batches are listed."
        ),
        "part_B_batch_no": (
            "Only valid, unused Polytec TC437 part-B batches are listed."
        ),
        "jig_id": "Only valid, unused jigs whose name contains sgf are listed.",
        "top_sensor_id": (
            "Only valid, unused Top-position sensors with a valid HV tail "
            "encapsulation are listed."
        ),
        "bottom_sensor_id": (
            "Only valid, unused Bottom-position sensors with a valid HV tail "
            "encapsulation are listed."
        ),
        "main_bridge_L_id": "Only valid, unused main bridges are listed.",
        "main_bridge_R_id": "Only valid, unused main bridges are listed.",
        "stump_bridge_seh_id": "Only valid, unused stump bridges are listed.",
        "stump_bridge_gb_id": "Only valid, unused stump bridges are listed.",
        "module_carrier_id": "Only valid, unused module carriers are listed.",
        "station_id": ("Only valid, active center-assembly stations are listed."),
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    part_A_batch_no = SelectField(
        "Polytec TC437 partA / Batch No", validators=[DataRequired()]
    )
    part_B_batch_no = SelectField(
        "Polytec TC437 partB / Batch No", validators=[DataRequired()]
    )
    glue_prepared_at = DateTimeLocalField(
        "Glue Prepared At", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    station_id = SelectField("Station ID", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    module_id = StringField(
        "Module Name (2S_18_C_NIS-1XXXX)", validators=[DataRequired()]
    )
    top_sensor_id = SelectField("Top Sensor ID", validators=[DataRequired()])
    bottom_sensor_id = SelectField("Bottom Sensor ID", validators=[DataRequired()])
    module_spacing = SelectField(
        "Module Spacing", choices=[("1.8mm", "1.8mm")], validators=[DataRequired()]
    )
    cooling_point = SelectField(
        "Cooling Point", choices=[(5, 5), (6, 6)], validators=[DataRequired()]
    )
    module_carrier_id = SelectField("Module Carrier ID", validators=[DataRequired()])
    main_bridge_L_id = SelectField(
        "Left Side Main Bridge ID", validators=[DataRequired()]
    )
    main_bridge_R_id = SelectField(
        "Right Side Main Bridge ID ", validators=[DataRequired()]
    )
    stump_bridge_seh_id = SelectField(
        "SEH Side Stump Bridge ID", validators=[DataRequired()]
    )
    stump_bridge_gb_id = SelectField(
        "GB Side Stump Bridge ID (Optional)", validators=[Optional()]
    )
    multi_file = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class NeedleMetrologyForm(FlaskForm):
    """Records the needle-metrology alignment measurement of a module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Needle Metrology"``. The route fills the choices for module,
    ``mitutoyo``-class stations and ``nmf`` jigs.

    ``delta_x`` (micrometers along strip length), ``delta_y``
    (micrometers along strip pitch), and ``rotation`` (microradians) are
    not entered on the form: they are computed by
    `calculate_and_plot_metrology` from the required top- and bottom-sensor
    CSV scans. Extra uploads and the comment are optional.
    """

    filter_help = {
        "module_id": ("Only valid, unused modules from Sensor Gluing are listed."),
        "jig_id": "Only valid, unused jigs whose name contains nmf are listed.",
        "station_id": "Only valid, active Mitutoyo stations are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    module_id = SelectField("module ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    top_csv_file = FileField("Upload Top Sensor CSV", validators=[DataRequired()])
    bottom_csv_file = FileField("Upload Bottom Sensor CSV", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SkeletonForm(FlaskForm):
    """Records the skeleton-preparation assembly step of a module skeleton.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Skeleton Preparation"``. The route fills the choices for the
    ground balancer, left/right FEHs, SEH, VTRx+, skeleton carrier
    fixture, both bending tools, and stations. ``skeleton_id`` is a
    read-only placeholder: the recorded ID is auto-generated at save
    time by ``get_skeleton_form_data`` from the chosen parts.

    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "feh_L_id": (
            "Only valid, unused FEH units whose ID contains FEH18L are listed."
        ),
        "feh_R_id": (
            "Only valid, unused FEH units whose ID contains FEH18R are listed."
        ),
        "seh_id": "Only valid, unused SEH units are listed.",
        "vtrx_id": "Only valid, unused VTRx+ units are listed.",
        "ground_balancer_id": ("Only valid, unused ground balancers are listed."),
        "carrier_id": (
            "Only valid, unused skeleton carrier fixtures whose name contains "
            "skcf are listed."
        ),
        "bending_tool_seh_id": (
            "Only valid, unused SEH bending tools whose name contains sehbt "
            "are listed."
        ),
        "bending_tool_gb_id": (
            "Only valid, unused ground-balancer bending tools whose name "
            "contains gbbt are listed."
        ),
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    skeleton_id = SelectField(
        "Skeleton ID (Autogenerated)",
        choices=["XP_GNDBN_XXX_FEHRXXX_FEHLXXX (where XXX is last 3 digit)"],
    )
    ground_balancer_id = SelectField("Ground Balancer ID", validators=[DataRequired()])
    feh_R_id = SelectField("FEH_R ID", validators=[DataRequired()])
    feh_L_id = SelectField("FEH_L ID", validators=[DataRequired()])
    seh_id = SelectField("SEH ID", validators=[DataRequired()])
    vtrx_id = SelectField("VTRx+ ID", validators=[DataRequired()])
    carrier_id = SelectField("Skeleton Carrier Fixture ID", validators=[DataRequired()])
    bending_tool_seh_id = SelectField(
        "SEH Bending Tool ID", validators=[DataRequired()]
    )
    bending_tool_gb_id = SelectField(
        "Ground Balancer Bending Tool ID", validators=[DataRequired()]
    )
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SkeletonTestForm(FlaskForm):
    """Records the electrical skeleton test of an assembled skeleton.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Skeleton Test"``. The route fills the choices for the skeleton
    and ``system_test`` stations. The Arduino and LV YAML configuration
    uploads are mandatory and are parsed to obtain the working
    datetime and environmental conditions; the ROOT output file of the
    test must also be uploaded.

    ``gipht_version`` records the GIPHT software version used.
    """

    filter_help = {
        "skeleton_id": (
            "Only valid skeletons without a valid Hybrid Gluing entry and "
            "whose status is not Disassemble are listed."
        ),
        "station_id": "Only valid, active system-test stations are listed.",
    }

    skeleton_id = SelectField("Skeleton ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    gipht_version = FloatField("Gipht Version", validators=[DataRequired()])
    arduino_yml_file = FileField("Upload Arduino YML File", validators=[DataRequired()])
    lv_yml_file = FileField("Upload LV YML File", validators=[DataRequired()])
    root_file = FileField("Upload Root File", validators=[DataRequired()])
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class SkeletonTestFormCLI(FlaskForm):
    """CLI variant of :class:`SkeletonTestForm`.

    Served by the ``GET/POST /CLI_skeleton_test_form`` route
    (``CLI_Skeleton_test_form()`` in ``app.py``, hidden from the GUI
    menu). Instead of SelectFields, the skeleton and station are
    entered as free-form strings, which
    ``get_skeleton_test_form_data_cli`` resolves against the database;
    an unknown name raises ``ValueError``. Note the route accepts a
    single ID per submission here, not a comma-separated list.

    The environmental fields come from parsing the uploaded Arduino
    YAML instead of being entered manually.
    """

    skeleton_id = StringField("Skeleton ID", validators=[DataRequired()])
    station_id = StringField("Station ID", validators=[DataRequired()])
    gipht_version = FloatField("Gipht Version", validators=[DataRequired()])
    arduino_yml_file = FileField("Upload Arduino YML File", validators=[DataRequired()])
    lv_yml_file = FileField("Upload LV YML File", validators=[DataRequired()])
    root_file = FileField("Upload Root File", validators=[DataRequired()])
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class HybridGluingForm(FlaskForm):
    """Records the hybrid-gluing step that glues a skeleton onto a module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Hybrid Gluing"``. The route fills the choices for the module
    (assembled via sensor gluing), skeleton, Polytec TC437 part-A and
    part-B glue batches, the station and the jig.

    ``glue_prepared_at`` captures when the two glue parts were mixed;
    the Polytec TC437 part-A/part-B batches are both compulsory.
    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "module_id": (
            "Only valid, unused Sensor Gluing modules not already used in "
            "Hybrid Gluing are listed."
        ),
        "skeleton_id": "Only valid, unused skeletons are listed.",
        "part_A_batch_no": (
            "Only valid, unused Polytec TC437 part-A batches are listed."
        ),
        "part_B_batch_no": (
            "Only valid, unused Polytec TC437 part-B batches are listed."
        ),
        "station_id": ("Only valid, active center-assembly stations are listed."),
        "jig_id": "Only valid, unused jigs whose name contains hgf are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    module_id = SelectField("Module Name", validators=[DataRequired()])
    skeleton_id = SelectField("Skeleton ID", validators=[DataRequired()])
    part_A_batch_no = SelectField(
        "Polytec TC437 partA / Batch No :", validators=[DataRequired()]
    )
    part_B_batch_no = SelectField(
        "Polytec TC437 partB / Batch No :", validators=[DataRequired()]
    )
    glue_prepared_at = DateTimeLocalField(
        "Glue Prepared At", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    station_id = SelectField("Station", validators=[DataRequired()])
    jig_id = SelectField("Jig", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class PullTestForm(FlaskForm):
    """Records the wire-bond pull test of a hybrid-glued module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Pull Test"``. The route fills the choices for the module
    (wire-bonded ones already tested are excluded), the
    ``pull_test`` stations, the ``wbf`` jigs and the quadrant under
    test (one of ``Bottom Left``, ``Bottom Right``, ``Top Left``,
    ``Top Right``); the pull-test results are uploaded as a CSV/Excel
    file in ``excel_file``.

    Temperature is in degrees Celsius and humidity in percent; extra
    uploads and the comment are optional.
    """

    filter_help = {
        "hybrid_gluing_id": (
            "Only valid, unused Hybrid Gluing modules without a valid "
            "Module Final entry are listed."
        ),
        "station_id": "Only valid, active pull-test stations are listed.",
        "jig_id": "Only valid, unused jigs whose name contains wbf are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    hybrid_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    quadrant = SelectField("Quadrant", validators=[DataRequired()])
    excel_file = FileField("Upload CSV/excel", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class WireBondingForm(FlaskForm):
    """Records the wire-bonding step of a hybrid-glued module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Wire Bonding"``. The route fills the choices for the module,
    station, bond wire, wire-bonder wedge tool and the top/bottom
    bonding jigs.

    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "hybrid_gluing_id": (
            "Only valid, unused Hybrid Gluing modules not yet used in Module "
            "Encapsulation are listed."
        ),
        "station_id": "Only valid, active wire-bonder stations are listed.",
        "top_jig_id": (
            "Only valid, unused wire-bonding fixtures whose name contains wbf "
            "and top are listed."
        ),
        "bottom_jig_id": (
            "Only valid, unused wire-bonding fixtures whose name contains wbf "
            "and bot are listed."
        ),
        "bond_wire_id": "Only valid, unused bond wire spools are listed.",
        "wire_bonder_wedge_tool_id": (
            "Only valid, unused wire-bonder wedge tools are listed."
        ),
    }

    temperature = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    hybrid_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    bond_wire_id = SelectField("Bond Wire ID", validators=[DataRequired()])
    wire_bonder_wedge_tool_id = SelectField(
        "Wire Bonder Wedge Tool ID", validators=[DataRequired()]
    )
    top_jig_id = SelectField("Top Jig ID", validators=[DataRequired()])
    bottom_jig_id = SelectField("Bottom Jig ID", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class ModuleEncapsulationForm(FlaskForm):
    """Records the module-encapsulation assembly step.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Module Encapsulation"``. The route fills the choices for the
    hybrid-glued module, glue part A/B batches, the encapsulation
    side, the jig and the station.

    ``glue_prepared_at`` captures when the two glue parts were mixed.
    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "hybrid_gluing_id": (
            "Only valid, unused Wire Bonding modules with fewer than two "
            "Module Encapsulation entries are listed."
        ),
        "glue_part_A_id": ("Only valid, unused Sylgard 186 part-A batches are listed."),
        "glue_part_B_id": ("Only valid, unused Sylgard 186 part-B batches are listed."),
        "jig_id": "Only valid, unused jigs whose name contains enf are listed.",
        "station_id": "Only valid, active glue-dispenser stations are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    hybrid_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    glue_part_A_id = SelectField("Glue Part A ID", validators=[DataRequired()])
    glue_part_B_id = SelectField("Glue Part B ID", validators=[DataRequired()])
    glue_prepared_at = DateTimeLocalField(
        "Glue Prepared At", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    encapsulation_side = SelectField("Encapsulation Side", validators=[DataRequired()])
    jig_id = SelectField("Jig ID", validators=[DataRequired()])
    station_id = SelectField("Station", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class ModuleEncapsulationGlueHeightTestForm(FlaskForm):
    """Records the glue-height test of an encapsulated module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Module Encapsulation Glue Height Test"``. The route limits
    ``module_encapsulation_id`` to encapsulations that passed
    (``test_passed``, bottom side), offers only the ``Bottom`` test
    side, and provides the height-test outcomes ``Below 1000um`` ...
    ``Above 1400um`` in ``height_test``; the ``enht`` height-tester
    jig is chosen from unused jigs.

    Temperature is in degrees Celsius and humidity in percent; uploads
    and the comment are optional.
    """

    filter_help = {
        "module_encapsulation_id": (
            "Only valid, unused Bottom-side Module Encapsulation entries that "
            "have not passed a glue-height test are listed."
        ),
        "jig_id": "Only valid, unused jigs whose name contains enht are listed.",
    }

    temp = FloatField("Temperature (°C)", validators=[DataRequired()])
    humidity = FloatField("Humidity (%)", validators=[DataRequired()])
    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    module_encapsulation_id = SelectField(
        "Encapsulated Module ID", validators=[DataRequired()]
    )
    test_side = SelectField("Test Side", validators=[DataRequired()])
    jig_id = SelectField("Height Tester Fixture ID", validators=[DataRequired()])
    height_test = SelectField("Height Test", validators=[DataRequired()])
    files = MultipleFileField("Upload Files (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class NoiseTestGiphtForm(FlaskForm):
    """Records the GIPHT noise test of a hybrid-glued module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Noise Test Gipht"``. The route fills the choices for the module,
    the ``system_test`` station, the run type and the test type; the
    Arduino, LV and HV YAML configurations are mandatory uploads (the
    Arduino YAML also supplies the working datetime and environmental
    conditions), while the IV YAML and ROOT test-output files are
    optional.

    ``gipht_version`` records the GIPHT software version used and
    ``test_path`` the location of the test data on the station PC.
    Saving also triggers the raw potato-data import in a background
    thread.
    """

    filter_help = {
        "hybrid_gluing_id": (
            "Only valid, unused modules from Hybrid Gluing are listed."
        ),
        "station_id": "Only valid, active system-test stations are listed.",
    }

    hybrid_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    station_id = SelectField("Station ID", validators=[DataRequired()])
    gipht_version = FloatField("Gipht Version", validators=[DataRequired()])
    run_type = SelectField("Run Type", validators=[DataRequired()])
    test_type = SelectField("Test Type", validators=[DataRequired()])
    test_path = StringField("Test Path at Station PC", validators=[DataRequired()])
    arduino_yml_file = FileField("Upload Arduino YML File", validators=[DataRequired()])
    lv_yml_file = FileField("Upload LV YML File", validators=[DataRequired()])
    hv_yml_file = FileField("Upload HV YML File", validators=[DataRequired()])
    iv_yml_file = FileField("Upload IV YML File (Optional)")
    root_file = FileField("Upload Root File (Optional)")
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class NoiseTestGiphtFormCLI(FlaskForm):
    """CLI variant of :class:`NoiseTestGiphtForm`.

    Served by the ``GET/POST /CLI_Noise_test_form`` route
    (``CLI_Noise_test_form()`` in ``app.py``, hidden from the GUI
    menu). The module, station, run type and test type are entered as
    free-form strings, which ``get_noise_test_Gipht_form_data_cli``
    resolves or validates against the database; an unknown value
    raises ``ValueError``. Note the route accepts a single ID per
    submission here, not a comma-separated list.
    """

    hybrid_gluing_id = StringField("Module ID", validators=[DataRequired()])
    station_id = StringField("Station ID", validators=[DataRequired()])
    gipht_version = FloatField("Gipht Version", validators=[DataRequired()])
    run_type = StringField("Run Type", validators=[DataRequired()])
    test_type = StringField("Test Type", validators=[DataRequired()])
    test_path = StringField("Test Path at Station PC", validators=[DataRequired()])
    arduino_yml_file = FileField("Upload Arduino YML File", validators=[DataRequired()])
    lv_yml_file = FileField("Upload LV YML File", validators=[DataRequired()])
    hv_yml_file = FileField("Upload HV YML File", validators=[DataRequired()])
    iv_yml_file = FileField("Upload IV YML File (Optional)")
    root_file = FileField("Upload Root File (Optional)")
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class ModuleFinalForm(FlaskForm):
    """Records the final QC status decision of a module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Module Final"``. The route fills ``sensor_gluing_id`` with
    module IDs that have not yet received a Module Final entry and
    fixes ``status`` choices to ``""``, ``Damaged``, ``Under test``,
    ``Needs repair``, ``Needs retest``, ``Good``, ``Bad`` and
    ``Not Usable``.

    Uploads and the comment are optional.
    """

    filter_help = {
        "sensor_gluing_id": (
            "Only valid Sensor Gluing modules without a valid Module Final "
            "entry are listed."
        ),
    }

    working_datetime = DateTimeLocalField(
        "Working Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    sensor_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    status = SelectField("Status", validators=[DataRequired()])
    files = MultipleFileField("Upload File (Optional)")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class ModuleAdditionalCommentForm(FlaskForm):
    """Adds a follow-up comment to an already-assembled module.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Module Additional Comment"``. The route fills
    ``sensor_gluing_id`` with all valid sensor-gluing module IDs
    (sorted by module number); unlike most workflow forms the comment
    itself is data-required, while the file upload is optional.
    """

    filter_help = {
        "sensor_gluing_id": "Only valid Sensor Gluing modules are listed.",
    }

    sensor_gluing_id = SelectField("Module ID", validators=[DataRequired()])
    comment = TextAreaField("Comments", validators=[DataRequired()])
    files = MultipleFileField("Upload File (Optional)")
    submit = SubmitField("Save")
    view = SubmitField("View")


class EditEntryForm(FlaskForm):
    """Edits an existing workflow-table entry's comment and files.

    Used by the ``GET/POST /edit_entry/...`` route (``edit_entry()`` in
    ``app.py``): on GET the current comment is pre-filled, and on
    valid submit the comment is updated, any new uploads are saved
    and prepended to the entry's file list, the change is committed
    and an "Updated" elog entry is written.
    """

    comment = TextAreaField("Comment", validators=[DataRequired()])
    file = MultipleFileField("Upload New Files", validators=[Optional()])
    submit = SubmitField("Submit Update")


class StatusUpdateForm(FlaskForm):
    """Changes the status of a workflow-table entry.

    Used by the ``GET/POST /status_update/...`` route
    (``status_update()`` in ``app.py``): the ``status`` choices are
    filled at render time with ``STATUS_LIST`` minus the entry's
    current status; on valid submit the comment and status are
    updated, the new status is appended to the entry's status
    history and the change is committed with an elog entry.
    """

    status = SelectField("Status", validators=[DataRequired()])
    comment = TextAreaField("Comments", validators=[Optional()])
    file = MultipleFileField("Upload New Files", validators=[Optional()])
    submit = SubmitField("Save")


# ------------------------------ Burn in Test Form (WorkFlow)------------------------------------->


class BurninTestStartForm(FlaskForm):
    """Registers the start of a burn-in test run.

    Posted to ``GET/POST /add_data`` when ``workflow_name`` is
    ``"Burnin Test"``. All ten ``module*N[L|R]_id`` slots share the
    same choice list of hybrid-glued module IDs and are not
    individually required, so a partly filled burn-in box can be
    registered; the station is limited to ``burnin`` stations.

    ``run`` is the run number and ``iteration_plan`` describes the
    planned cycle iterations; uploads and the comment are optional.
    """

    filter_help = {
        "station_id": "Only stations whose name contains burnin are listed.",
    }

    run_start_date_time = DateTimeLocalField(
        "Run Start Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    station_id = SelectField("Station ID", validators=[DataRequired()])
    run = IntegerField("Run Number", validators=[DataRequired()])
    iteration_plan = StringField("Iteration Plan", validators=[DataRequired()])
    module1L_id = SelectField("Module 1L")
    module2L_id = SelectField("Module 2L")
    module3L_id = SelectField("Module 3L")
    module4L_id = SelectField("Module 4L")
    module5L_id = SelectField("Module 5L")
    module1R_id = SelectField("Module 1R")
    module2R_id = SelectField("Module 2R")
    module3R_id = SelectField("Module 3R")
    module4R_id = SelectField("Module 4R")
    module5R_id = SelectField("Module 5R")
    files = MultipleFileField("Upload Files (Optional): ")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


class BurninTestStopForm(FlaskForm):
    """Closes a burn-in test run and uploads its result files.

    Served by the ``GET/POST /burnin_test_stop/<primary_id>/<run_number>``
    route (``burnin_test_stop()`` in ``app.py``): the previous comment
    is passed in as the default and ``run`` is limited to the current
    run number. The burn-in box ROOT file is required; the power
    supply, tracker and tracker-monitor ROOT files, the iteration
    list and module-placement JSON files and the cycle count are
    optional.
    """

    run_stop_date_time = DateTimeLocalField(
        "Run Stop Datetime", format="%Y-%m-%dT%H:%M", validators=[DataRequired()]
    )
    run = SelectField("Run Number", validators=[DataRequired()])
    cycle_count = IntegerField("Cycle Count (Optional)")
    iteration_list = FileField("Iteration List Json (Optional)")
    module_placement = FileField("Module Placement Json (Optional)")
    burnin_box_root_file = FileField("Burninbox Root File", validators=[DataRequired()])
    power_supply_root_file = FileField("Power Supply Root File (Optional)")
    tracker_root_file = FileField("Tracker Root File (Optional)")
    tracker_monitor_root_file = FileField("Tracker Monitor Root File (Optional)")
    files = MultipleFileField("Upload Files (Optional): ")
    comment = TextAreaField("Comments", validators=[Optional()])
    submit = SubmitField("Save")
    view = SubmitField("View")


# ------------------------------ Burn in Test Form End ------------------------------------->

# –––––––––––––Bulk Detach form----------------------⩾


class BulkDetach(FlaskForm):
    """Collects the part names to detach in bulk from a campaign.

    Used by the ``GET/POST /bulk_detach/<category>`` route
    (``Bulk_Detach()`` in ``app.py``) as the first preview step: names
    are entered free-form in the textarea (separated by commas or any
    whitespace) for the SEH / module carrier / ground balancer / VTRx+
    tables and resolved to database IDs before the confirm step.
    """

    names = TextAreaField("The names to be detached", validators=[DataRequired()])
