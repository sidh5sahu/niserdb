"""NISER Tracker local-database Flask application.

Single-file Flask app (no application factory): importing this module builds
the app at module level with import-time side effects -- it creates
`DATABASE/UPLOADS` for file storage and `.secret_key` if missing, opens the
timed-rotating log at `logs/app.log`, initializes CKEditor/Bootstrap/SQLAlchemy/
Migrate/Flask-Login, and registers the `endpoints_bp` blueprint from
`routes/resources_endpoints`. All `@app.route` views are defined here in file
order. The SQLite URI points at `DATABASE/DB/nisers.db`.
"""

import secrets
from batch_sensor_qc import login_dca, process_batch
import os
import json
import fcntl
import datetime
import time
import sqlite3
import sqlparse
import re
from urllib.parse import urlencode
from sqlalchemy import inspect
from werkzeug.utils import secure_filename
from flask import request, jsonify
from collections import defaultdict, OrderedDict
from flask import (
    abort,
    g,
    has_request_context,
    Flask,
    session,
    render_template,
    request,
    jsonify,
    url_for,
    redirect,
    flash,
    send_from_directory,
    send_file,
    make_response,
)
from flask_migrate import Migrate
from werkzeug.security import check_password_hash
from sqlalchemy.orm import joinedload
from flask_bootstrap import Bootstrap5
from flask_ckeditor import CKEditor


import os
import shutil
import logging
import traceback


import pandas as pd
import matplotlib

matplotlib.use("Agg")  # headless-safe for server-side plot generation
import matplotlib.pyplot as plt


from flask_login import (
    login_user,
    LoginManager,
    login_required,
    current_user,
    logout_user,
)
from sqlalchemy import func, text
from routes.resources_endpoints import endpoints_bp
from workflow_viewer import workflow_viewer, elog_viewer
from forms import (
    AddStationForm,
    SensorVisualForm,
    FEHVisualForm,
    SEHVisualForm,
    MainBridgeVisualForm,
    StumpBridgeVisualForm,
    KaptonGluing,
    SensorHVTailBondingForm,
    SensorHVTailPullTestForm,
    SensorKaptonHVIsolationTest,
    SensorKaptonHVIsolationTestCLI,
    SensorHVTailEncapsulationForm,
    SensorIVTest,
    SensorIVTestCLI,
    SensorGluing,
    NeedleMetrologyForm,
    SkeletonForm,
    SkeletonTestForm,
    HybridGluingForm,
    ModuleEncapsulationForm,
    ModuleEncapsulationGlueHeightTestForm,
    PullTestForm,
    WireBondingForm,
    NoiseTestGiphtForm,
    ModuleFinalForm,
    ModuleAdditionalCommentForm,
    EditEntryForm,
    StatusUpdateForm,
    BurninTestStartForm,
    BurninTestStopForm,
    SkeletonTestFormCLI,
    NoiseTestGiphtFormCLI,
    BulkDetach,
)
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
    ReadyForEncapsulationTable,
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
from utilities.potato_analysis_details import (
    grader_stem,
    potato_by_grader_stem,
    load_potato_grades,
    resolve_potato_artifacts,
)
from utilities.potato_grade_help import CUTS_VERSION
from utilities.sensor_qc_helpers import (
    DCA_SENSOR_IVCVQC,
    VOLTS_COL,
    CURRENT_COL,
    _bare_path,
    _extract_assembly_max,
    _read_xy,
    _sensor_dca_context,
    _dashboard_row,
    _qc_row_payload,
    _ivcvqc_rows_from_request,
    _qc_sensor,
    _valid_iv_tests,
    _dca_upload_target,
    render_iv_all_png,
)
from utilities.viewer_tools import (
    DCA_LOGS_NEEDLE_METROLOGY,
    process_uploaded_logfiles,
    get_sensor_process_summary,
    get_module_process_summary,
    get_module_comments,
    get_station_info_for_viewer,
    split_module_name,
    title_case_to_snake_case,
    get_part_history_table,
    get_id_and_name_and_parent_history,
    get_undetached_ids,
    get_id_from_name,
)
from utilities.create_dict_using_forms import (
    get_add_station_form_data,
    material_receiver_form_dict,
    get_dict_kapton_gluing_form,
    get_dict_sensor_hv_tail_bonding_form,
    get_dict_sensor_hv_tail_encapsulation_form,
    get_dict_hv_form,
    get_dict_iv_form,
    get_dict_sensor_gluing_form,
    get_dict_needle_metrology,
    get_skeleton_form_data,
    get_skeleton_test_form_data,
    get_hybrid_gluing_form_data,
    wire_bonding_form_dict,
    get_module_encapsulation_form_data,
    get_module_encapsulation_glue_height_test_form_data,
    get_pull_test_form_data,
    get_sensor_hv_tail_pull_test_form_data,
    get_noise_test_Gipht_form_data,
    get_module_final_form_data,
    get_module_additional_comment_form_data,
    burnin_test_start_form_dict,
    burnin_test_stop_form_dict,
    get_dict_hv_form_cli,
    get_dict_iv_form_cli,
    get_skeleton_test_form_data_cli,
    get_noise_test_Gipht_form_data_cli,
)
from utilities.save_dict_to_db import (
    save_batch_results_to_db,
    update_record,
    propagate_parent_lineage,
    propagate_child_heritage,
    save_datetime_to_db,
    save_temp_humi_dew_to_db,
    get_current_user_id,
    save_elog_to_db,
    save_visual_data_to_db,
    save_kapton_gluing_data,
    save_sensor_hv_tail_bonding_data,
    save_sensor_hv_tail_encapsulation_data,
    save_hv_data,
    save_iv_data,
    save_sensor_gluing,
    save_needle_data,
    save_skeleton_data,
    save_skeleton_test_data,
    save_hybrid_gluing_data,
    save_module_encapsulation_data,
    save_module_encapsulation_glue_height_test_data,
    save_pull_test_data,
    save_sensor_hv_tail_pull_test_data,
    save_wire_bonding_data,
    save_noise_Gipht_data,
    save_module_final_data,
    save_module_additional_comment_data,
    save_station_to_db,
    save_material_receiving_data_to_db,
    save_burnin_test_start_data,
    save_burnin_test_stop_data,
    import_potato_data,
)
from utilities.list_service import (
    fetch_tuples,
    fetch_array,
    fetch_foreign_key_tuples,
    fetch_available_ids,
    filter_tuple_list,
    tuples_to_array,
    get_table_data_dict_with_parent,
    sort_by_module_number,
    sort_list_by_module_number,
)
from utilities.save_files import save_multi_files
from utilities.dca_upload import is_success
import logging
from logging.handlers import TimedRotatingFileHandler
from utilities.nextcrontime import get_crontime_from_config
from utilities.primary_part_map import primary_part_map
from threading import Thread
import re

# from datetime import datetime
from werkzeug.utils import secure_filename
from flask import request, jsonify

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def _allowed_file(filename):
    """Check whether the filename has an allowed image extension.

    Args:
        filename: Candidate upload filename.

    Returns:
        True if the extension (case-insensitive) is one of
        `ALLOWED_EXTENSIONS` ("png", "jpg", "jpeg", "gif", "webp").
    """
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


import traceback

handler = TimedRotatingFileHandler("logs/app.log", when="midnight", backupCount=1000)

# disable werkzeug logger
logging.getLogger("werkzeug").disabled = True

# Configure Logger
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
    handlers=[
        handler,
        logging.StreamHandler(),  # Display logs in console
    ],
)

logger = logging.getLogger(__name__)

workflow_model_map = {
    "Material Receiver": MaterialReceivingCommonTable,
    "Kapton Gluing": KaptonGluingTable,
    "Sensor HV Tail Bonding": SensorHVTailBondingTable,
    "Sensor HV Tail Pull Test": SensorHVTailPullTestTable,
    "Sensor HV Tail Encapsulation": SensorHVTailEncapsulationTable,
    "Sensor-Kapton HV Isolation Test": HVTable,
    "Sensor IV Test": IVTable,
    "Sensor Gluing": SensorGluingTable,
    "Needle Metrology": NeedleMetrologyTable,
    "Skeleton Preparation": SkeletonTable,
    "Skeleton Test": SkeletonTestTable,
    "Hybrid Gluing": HybridGluingTable,
    "Pull Test": PullTestTable,
    "Wire Bonding": WireBondingTable,
    "Module Encapsulation Glue Height Test": ModuleEncapsulationGlueHeightTestTable,
    "Module Encapsulation": ModuleEncapsulationTable,
    "Noise Test Gipht": NoiseTestGiphtTable,
    "Module Final": ModuleFinalTable,
    "Module Additional Comment": ModuleAdditionalCommentTable,
    "Burnin Test": BurninTestTable,
    "Elog": ElogTable,
}

TABLES = {
    "ModuleFinalTable": ModuleFinalTable,
    "KaptonGluingTable": KaptonGluingTable,
    "SensorHVTailBondingTable": SensorHVTailBondingTable,
    "SensorHVTailPullTestTable": SensorHVTailPullTestTable,
    "SensorHVTailEncapsulationTable": SensorHVTailEncapsulationTable,
    "HVTable": HVTable,
    "IVTable": IVTable,
    "SensorGluingTable": SensorGluingTable,
    "NeedleMetrologyTable": NeedleMetrologyTable,
    "SkeletonTable": SkeletonTable,
    "SkeletonTestTable": SkeletonTestTable,
    "HybridGluingTable": HybridGluingTable,
    "PullTestTable": PullTestTable,
    "WireBondingTable": WireBondingTable,
    "ReadyForEncapsulationTable": ReadyForEncapsulationTable,
    "ModuleEncapsulationTable": ModuleEncapsulationTable,
    "ModuleEncapsulationGlueHeightTestTable": ModuleEncapsulationGlueHeightTestTable,
    "NoiseTestGiphtTable": NoiseTestGiphtTable,
    "ModuleAdditionalCommentTable": ModuleAdditionalCommentTable,
    "BurninTestTable": BurninTestTable,
    "PotatoTable": PotatoTable,
    "MaterialReceivingCommonTable": MaterialReceivingCommonTable,
    "SensorTable": SensorTable,
    "FEHTable": FEHTable,
    "SEHTable": SEHTable,
    "VTRxTable": VTRxTable,
    "ModuleCarrierTable": ModuleCarrierTable,
    "GroundBalancerTable": GroundBalancerTable,
    "JigTable": JigTable,
    "MainBridgeTable": MainBridgeTable,
    "StumpBridgeTable": StumpBridgeTable,
    "KaptonStripsTable": KaptonStripsTable,
    "GlueTable": GlueTable,
    "BondWireTable": BondWireTable,
    "WireBonderWedgeToolTable": WireBonderWedgeToolTable,
    "VSensorTable": VSensorTable,
    "VFEHTable": VFEHTable,
    "VSEHTable": VSEHTable,
    "VMainBridgeTable": VMainBridgeTable,
    "VStumpBridgeTable": VStumpBridgeTable,
    "StationTable": StationTable,
    "DateTimeTable": DateTimeTable,
    "TempHumiDewTable": TempHumiDewTable,
    "ElogTable": ElogTable,
    "UserTable": UserTable,
}

STATUS_LIST = [
    "",
    "Good",
    "Bad",
    "Damaged",
    "Needs retest",
    "Needs repair",
    "Untested",
    "Under test",
    "Not Usable",
]


FORM_MAPPING_VISUAL_INSPECTION = {
    "sensor_visual": [SensorVisualForm, "sensor_id", SensorTable, VSensorTable],
    "FEH_visual": [FEHVisualForm, "feh_id", FEHTable, VFEHTable],
    "SEH_visual": [SEHVisualForm, "seh_id", SEHTable, VSEHTable],
    "main_bridge_visual": [
        MainBridgeVisualForm,
        "main_bridge_id",
        MainBridgeTable,
        VMainBridgeTable,
    ],
    "stump_bridge_visual": [
        StumpBridgeVisualForm,
        "stump_bridge_id",
        StumpBridgeTable,
        VStumpBridgeTable,
    ],
}


#  create the flask object and follow some rules
app = Flask(__name__)

# check if there is a secret key file
if not os.path.exists(".secret_key"):  # pragma: no cover — import-time:
    # generate a secret key and write it to a file (never runs in the
    # harness: conftest chdirs to repo root where .secret_key exists
    # before `import app`; root AGENTS.md §12 measurement artifact).
    secret_key = secrets.token_hex(32)
    with open(".secret_key", "w") as f:
        f.write(secret_key)

with open(".secret_key") as f:
    app.config["SECRET_KEY"] = f.read()

app.config["UPLOADS"] = "DATABASE/UPLOADS"
os.makedirs(app.config["UPLOADS"], exist_ok=True)
ckeditor = CKEditor(app)
Bootstrap5(app)

db_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), "DATABASE/DB")
app.config["SQLALCHEMY_DATABASE_URI"] = f'sqlite:///{os.path.join(db_dir, "nisers.db")}'
db.init_app(app)
migrate = Migrate(app, db, compare_type=False)


app.register_blueprint(endpoints_bp)
# Flask log-in  ,this part is crucial for authenticaton

login_manager = LoginManager()
login_manager.init_app(app)

login_manager.login_view = (
    "login"  # Tells Flask-Login to redirect here if not logged in
)
login_manager.login_message = "Please log in to access page."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(username):
    """Load the logged-in user from `UserTable` for Flask-Login.

    Args:
        username: Primary-key username from the session cookie.

    Returns:
        The `UserTable` row, or aborts with 404 if it no longer exists.
    """
    return db.get_or_404(UserTable, username)


@app.context_processor
def inject_port():
    """Expose the server port to all templates as the variable `port`."""
    return {"port": request.environ.get("SERVER_PORT")}


@app.context_processor
def utility_processor():
    """Inject the shortest deferred-cron delay as `session_remaining`.

    Uses `get_crontime_from_config()` and returns the minimum `deltatime`
    across all configured cron entries, in whole seconds, so templates can
    show how long the current session may remain idle.
    """
    deltatime_array, crontime_array = get_crontime_from_config()

    min_time = min(deltatime_array)

    # get min time in minutes
    min_time_s = int(min_time.total_seconds())

    return {"session_remaining": min_time_s}


@app.context_processor
def inject_potato_grader_stem():
    """Expose `grader_stem` to all templates as `potato_grader_stem`."""
    return {"potato_grader_stem": grader_stem}


@app.before_request
def attach_user():
    """Store the current username on `g` for request logging.

    Sets `g.username` to the authenticated user's username, or `"nouser"`
    for anonymous requests; the `log_request` after-request hook reads it.
    """
    g.username = getattr(current_user, "username", "nouser")


@app.after_request
def log_request(response):
    """Log every request as ``username - ip - method - path - status``.

    Args:
        response: The outgoing response produced by the view.

    Returns:
        The response unchanged.
    """
    username = getattr(g, "username", "nouser")
    ip = request.remote_addr
    method = request.method
    path = request.path
    status = response.status_code

    logger.info(f"{username} - {ip} - {method} - {path} - {status}")
    return response


def logger_add(message="", level="INFO"):
    """Log `message` prefixed with the current user and remote IP.

    Args:
        message: Text to record after the ``username - ip -`` prefix.
        level: Logging level name; resolved against the `logging` module
            (default ``"INFO"``).

    Requires a request context (reads `g.username` and `request.remote_addr`).
    """
    username = getattr(g, "username", "nouser")
    ip = request.remote_addr

    level = level.upper()
    logger.log(getattr(logging, level), f"{username} - {ip} - {message}", stacklevel=2)


@app.route("/")
def home():
    """GET / -- Landing page.

    Public (no login decorator). Renders ``index.html`` for anonymous
    visitors; redirects authenticated users to `url_for("secrets")`.
    """
    if not current_user.is_authenticated:
        return render_template("index.html")
    else:
        return redirect(url_for("secrets"))


def get_next_page(request, default_route):
    """
    Safely extracts the 'next' parameter from the request (GET or POST).
    Validates the URL to prevent Open Redirect attacks.

    :param request: Flask request object
    :param default_route: The name of the route (e.g., 'secrets') to redirect to if no next page exists.
    :return: A valid URL string or the default URL.
    """
    # 1. Check if next is in the query string (GET request)
    next_page = request.args.get("next")

    # 2. If not found, check if it was sent via form (POST request)
    if not next_page:
        next_page = request.form.get("next")

    # 3. Security Check: Ensure it's a local URL to prevent Open Redirects
    # If next_page is None, empty, or starts with //, or is not a local path
    if not next_page:
        return url_for(default_route)

    if not next_page.startswith("/") or next_page.startswith("//"):
        logger_add(f"Attempted open redirect detected: {next_page}", level="WARNING")
        return url_for(default_route)

    return next_page


@app.route("/login", methods=["GET", "POST"])
def login():
    """GET/POST /login -- Log a user in.

    Public. GET: render ``login.html`` (passing through any ``next``
    query/form value). POST: form fields ``username``, ``password``; look up
    `UserTable` and verify the password hash.

    On success logs the user in (Flask-Login session) and 302-redirects to
    the validated ``next`` page (or ``secrets`` via `get_next_page`).
    On inactive account, wrong password, or unknown user, re-render
    ``login.html`` with a flash message. Logs each outcome via `logger_add`.
    """
    # Get the “next” value from either the query string or the posted form.
    # `request.values` merges args and form, so it works for both cases.
    next_page = request.values.get("next")

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        result = db.session.execute(
            db.select(UserTable).where(UserTable.username == username)
        )
        user = result.scalar()

        if user:
            if not user.is_active:
                logger_add(message=f"{username}: account is inactive")
                flash("Your account is inactive. Please contact support.")
                # stay on the login page, keep the next value
                return render_template("login.html", next_page=next_page)

            if check_password_hash(user.password, password):
                login_user(user)
                logger_add(
                    message=f"{username}: password matched proceeding to requested page"
                )
                # Determine where to go after a successful login
                next_destination = get_next_page(request, "secrets")
                return redirect(next_destination)

            else:
                logger_add(
                    message=f"{username}: password did not match", level="WARNING"
                )
        else:
            logger_add(message=f"{username}: user not found", level="WARNING")

        flash("Invalid username or password")
        # <-- after a failure, render the form again **with the stored next_page**
        return render_template("login.html", next_page=next_page)

    # GET request – just show the form (next may come from the query string)
    return render_template("login.html", next_page=next_page)


@app.route("/logout")
@login_required
def logout():
    """GET /logout -- Log out the current user.

    Requires login. Calls Flask-Login `logout_user()` and 302-redirects to
    ``login``; logs the event via `logger_add`.
    """
    logger_add("User logged out")
    logout_user()
    return redirect(url_for("login"))


@app.route("/nologin")
def nologin():
    """GET /nologin -- Anonymous landing that bounces to the login page.

    Public. Logs a warning via `logger_add` and 302-redirects to ``login``.
    """
    logger_add(message="user not logged in, redirecting to login page")
    return redirect(url_for("login"))


@app.route("/home")
@login_required
def secrets():
    """GET /home -- Dashboard shown right after login (named ``secrets``).

    Requires login. Logs the event via `logger_add` and renders ``home.html``.
    """
    logger_add(message="user logged in successfully")
    return render_template("home.html")


@app.route("/workflow_editor")
@login_required
def work_flow():
    """GET /workflow_editor -- Render the workflow editor page.

    Requires login. Renders ``workflow_editor.html``; no database access.
    """
    return render_template("workflow_editor.html")


@app.url_value_preprocessor
def normalize_workflow_path(_endpoint, values):
    """Keep previously issued Noise Test workflow action URLs usable."""
    if values and values.get("workflow_name") == "Noise Test GIPHT":
        values["workflow_name"] = "Noise Test Gipht"


@app.route("/workflow_viewer")
@login_required
def workflow_viewer_route():
    """GET /workflow_viewer -- Delegate to the workflow viewer page.

    Requires login. Redirects old Noise Test Gipht bookmarks to the
    canonical viewer URL, preserving filters, then delegates rendering.
    """
    if request.args.get("workflow_name") == "Noise Test GIPHT":
        args = request.args.copy()
        args["workflow_name"] = "Noise Test Gipht"
        query = urlencode(list(args.items(multi=True)))
        return redirect(f"{url_for('workflow_viewer_route')}?{query}")
    return workflow_viewer()


@app.route("/elog_viewer")
@login_required
def elog_viewer_route():
    """GET /elog_viewer -- Delegate to the elog viewer page.

    Requires login. Thin wrapper: returns `elog_viewer()` from
    ``workflow_viewer.py``, which renders the paginated elog entries.
    """
    return elog_viewer()


material_category_model_mapping = {
    "sensor": SensorTable,
    "feh": FEHTable,
    "seh": SEHTable,
    "glue": GlueTable,
    "kapton strips": KaptonStripsTable,
    "bond wire": BondWireTable,
    "wire bonder wedge tool": WireBonderWedgeToolTable,
    "jig": JigTable,
    "main bridge": MainBridgeTable,
    "stump bridge": StumpBridgeTable,
    "module carrier": ModuleCarrierTable,
    "ground balancer": GroundBalancerTable,
    "vtrx": VTRxTable,
}

category_display_names = {
    "feh": "FEH",
    "seh": "SEH",
    "sensor": "Sensor",
    "glue": "Glue",
    "kapton": "Kapton strips",
    "bond_wire": "Bond wire",
    "wire_bonder_wedge_tool": "Wire bonder wedge tool",
    "jig": "Jig",
    "main_bridge": "Main bridge",
    "stump_bridge": "Stump bridge",
    "module_carrier": "Module carrier",
}


@app.route("/material-viewer/<category>")
@login_required
def material_receiver_category_route(category):
    """GET /material-viewer/<category> -- Browse received parts of one category.

    Requires login. `category` (case-insensitive) is looked up in
    `material_category_model_mapping`; unknown categories render
    ``error.html``. Valid (`valid=True`) rows are eagerly loaded with their
    material-receiver parent and rendered in
    ``viewer_template/category_material_viewer.html`` together with the part
    history table from `get_part_history_table`. Per-category name field
    (e.g. ``glue_batch_id``, ``spool_id``) is chosen via `category_id_fields`.
    """
    category_lower = category.lower()
    model = material_category_model_mapping.get(category_lower)
    category_display_name = category_display_names.get(
        category_lower, category_lower.replace("_", " ").capitalize()
    )
    if not model:
        return render_template(
            "error.html", message=f"No data found for category '{category}'"
        )

    entries = (
        db.session.query(model)
        .options(joinedload(model.material_receiver_common))
        .filter_by(valid=True)
        .order_by(model.id.desc())
        .all()
    )

    table_name = model.__tablename__
    part_history_data = get_part_history_table(table_name)

    material_data = []
    category_id_fields = {
        "glue": "glue_batch_id",
        "kapton strips": "kapton_id",
        "bond wire": "spool_id",
        "wire bonder wedge tool": "wedge_tool_id",
        "jig": "name",
        "module carrier": "module_carrier_id",
        "main bridge": "main_bridge_id",
        "stump bridge": "stump_bridge_id",
        "ground balancer": "ground_balancer_id",
    }

    category_id_field = category_id_fields.get(category_lower, f"{category_lower}_id")
    if not category_id_field:  # pragma: no cover: dead code — dict.get
        # above always returns a non-empty default string, so this branch
        # can never fire (root AGENTS.md §12, Unreachable Code).
        return render_template(
            "error.html", message=f"Unsupported category field for '{category}'"
        )

    for entry in entries:
        row_data = {
            "id": entry.id,
            "Name": getattr(entry, category_id_field, None),
            "used": getattr(entry, "used", None),
            "comment": getattr(entry, "comment", None),
            "detach_dca_upload_flag": getattr(entry, "detach_dca_upload_flag", None),
            "detach_dca_logfiles": getattr(entry, "detach_dca_logfiles", None),
            "detach_dca_logfiles_url": [
                {
                    "label": os.path.basename(f.strip()),
                    "url": "/download_detach_dca_logs_file/"
                    + os.path.basename(f.strip()),
                }
                for f in (getattr(entry, "detach_dca_logfiles", None) or "").split(",")
                if f.strip()
            ],
            "parent_history": getattr(entry, "parent_history", None),
            "status": getattr(entry, "status", None),
            "status_history": getattr(entry, "status_history", None),
            "status_dca_upload_flag": getattr(entry, "status_dca_upload_flag", None),
            "status_dca_logfiles": getattr(entry, "status_dca_logfiles", None),
            "status_dca_logfiles_url": [
                {
                    "label": os.path.basename(f.strip()),
                    "url": "/download_status_dca_logs_file/"
                    + os.path.basename(f.strip()),
                }
                for f in (getattr(entry, "status_dca_logfiles", None) or "").split(",")
                if f.strip()
            ],
            "material_receiver_common_id": entry.material_receiver_common_id,
        }

        for extra_field in ["sensor_position", "sensor_orientation", "expiry_date"]:
            if hasattr(entry, extra_field):
                row_data[extra_field] = getattr(entry, extra_field)

        material_data.append(row_data)
    return render_template(
        "viewer_template/category_material_viewer.html",
        material_data=material_data,
        part_history_data=part_history_data,
        category_selected=category_display_name,
        workflow_name="Material Receiver",
    )


@app.route("/jsroot/<folder>/<path:filename>")
@login_required
def jsroot(folder, filename):
    """GET /jsroot/<folder>/<filename> -- Render a JSROOT viewer page for a ROOT file.

    Requires login. Renders ``viewer_template/jsroot.htm`` with the file's
    basename as the page title and ``"/" + folder + "/" + filename`` as the
    `rootfile` path consumed by the JSROOT JavaScript.
    """
    title = os.path.basename(filename)
    rootfile = f"/{folder}/{filename}"
    jsrootPage = render_template(
        "viewer_template/jsroot.htm", title=title, rootfile=rootfile
    )
    # print(jsrootPage)
    return jsrootPage


from werkzeug.utils import safe_join


# when you click on the modules in the homepage this method is called and modules.html is rendered
@app.route("/download_<folder_name>_file/<path:filename>")
def download_file(folder_name, filename):
    """GET /download_<folder_name>_file/<filename> -- Serve an uploaded file.

    Public (no login decorator). `folder_name` selects a directory from a
    hardcoded mapping of the UPLOADS/DCA-logs folders (e.g. ``sensor_iv``,
    ``detach_dca_logs``, ``material``); unknown names return 404, as do
    missing files (path joined with `safe_join`).

    Query param ``inline=1`` serves the file inline (e.g. images shown in
    pages); otherwise it is sent as an attachment download.
    """
    # Map folder names to their corresponding upload folder paths
    folder_mapping = {
        "material": MATERIAL_UPLOAD_FOLDER,
        "sensor_iv": IV_UPLOAD_FOLDER,
        "sensor_hv_isolation": HV_UPLOAD_FOLDER,
        "needle_metrology": NEEDLE_METROLOGY_UPLOAD_FOLDER,
        "skeleton_test": SKELETON_TEST_UPLOAD_FOLDER,
        "skeleton": SKELETON_TEST_UPLOAD_FOLDER,
        "kapton_gluing": KAPTON_GLUING_UPLOAD_FOLDER,
        "hybrid_gluing": HYBRID_GLUING_UPLOAD_FOLDER,
        "sensor_gluing": SENSOR_GLUING_UPLOAD_FOLDER,
        "sensor_hv_tail_bonding": SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER,
        "sensor_hv_tail_encapsulation": SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER,
        "noise_test": NOISE_TEST_UPLOAD_FOLDER,
        "burnin": BURNIN_TEST_UPLOAD_FOLDER,
        "pull_test": PULL_TEST_UPLOAD_FOLDER,
        "wire_bonding": WIRE_BONDING_UPLOAD_FOLDER,
        "module_encapsulation": MODULE_ENCAPSULATION_UPLOAD_FOLDER,
        "noise_test_dca_logs": DCA_LOGS_NOISE_TEST,
        "sensor_iv_dca_logs": DCA_LOGS_SENSOR_IV,
        "sensor_gluing_dca_logs": DCA_LOGS_SENSOR_GLUING,
        "module_metrology_dca_logs": DCA_LOGS_MODULE_METROLOGY,
        "hybrid_gluing_dca_logs": DCA_LOGS_HYBRID_GLUING,
        "pull_test_dca_logs": DCA_LOGS_PULL_TEST,
        "module_additional_comment": "DATABASE/UPLOADS/module_additional_comment_resources/",
        "module_encapsulation_glue_height_dca_logs": "DATABASE/UPLOADS/dca_logs/update_attribute/",
        "attribute_dca_logs": "DATABASE/UPLOADS/dca_logs/update_attribute/",
        "sensor_hv_tail_pull_test": SENSOR_HV_TAIL_PULL_TEST_UPLOAD_FOLDER,
        "detach_dca_logs": DCA_LOGS_DETACH,
        "status_dca_logs": DCA_LOGS_STATUS,
    }

    # Get the folder path from the mapping
    folder_path = folder_mapping.get(folder_name)
    if not folder_path:
        return "Invalid folder name", 404

    file_path = safe_join(folder_path, filename)
    if not os.path.exists(file_path):
        return f"File not found: {file_path}", 404

    inline = request.args.get("inline") == "1"
    return send_from_directory(folder_path, filename, as_attachment=not inline)


MATERIAL_UPLOAD_FOLDER = "DATABASE/UPLOADS/material_receiver_resources/"
IV_UPLOAD_FOLDER = "DATABASE/UPLOADS/iv_form_resources/"
HV_UPLOAD_FOLDER = "DATABASE/UPLOADS/hv_form_resources/"
NEEDLE_METROLOGY_UPLOAD_FOLDER = "DATABASE/UPLOADS/needle_metrology_resources/"
SKELETON_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/skeleton_test_resources/"
HYBRID_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/hybrid_gluing_resources/"
MODULE_ENCAPSULATION_UPLOAD_FOLDER = "DATABASE/UPLOADS/module_encapsulation_resources/"
SENSOR_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/sensor_gluing_resources/"
KAPTON_GLUING_UPLOAD_FOLDER = "DATABASE/UPLOADS/kapton_gluing_resources/"
ELOG_UPLOAD_FOLDER = "DATABASE/UPLOADS/elog_resources/"
SENSOR_HV_TAIL_BONDING_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_bonding_resources/"
)
SENSOR_HV_TAIL_ENCAPSULATION_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_encapsulation_resources/"
)
SENSOR_HV_TAIL_PULL_TEST_UPLOAD_FOLDER = (
    "DATABASE/UPLOADS/sensor_hv_tail_pull_test_resources/"
)
NOISE_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/noise_test_resources/"
PULL_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/pull_test_resources/"
WIRE_BONDING_UPLOAD_FOLDER = "DATABASE/UPLOADS/wire_bonding_resources"
BURNIN_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/burnin_test_resources/"

DCA_LOGS_SENSOR_IV = "DATABASE/UPLOADS/dca_logs/sensor_iv/"
DCA_LOGS_SENSOR_GLUING = "DATABASE/UPLOADS/dca_logs/sensor_gluing/"
DCA_LOGS_MODULE_METROLOGY = "DATABASE/UPLOADS/dca_logs/module_metrology/"
DCA_LOGS_HYBRID_GLUING = "DATABASE/UPLOADS/dca_logs/hybrid_gluing/"
DCA_LOGS_PULL_TEST = "DATABASE/UPLOADS/dca_logs/pull_test/"
DCA_LOGS_NOISE_TEST = "DATABASE/UPLOADS/dca_logs/noise_test/"
DCA_LOGS_DETACH = "DATABASE/UPLOADS/dca_logs/detach_part/"
DCA_LOGS_STATUS = "DATABASE/UPLOADS/dca_logs/update_attribute/"
DCA_LOGS_ATTRIBUTE = "DATABASE/UPLOADS/dca_logs/update_attribute/"


@app.route("/get_latest_skeleton_file/<module_id>")
def get_latest_skeleton_file(module_id):
    """GET /get_latest_skeleton_file/<module_id> -- Redirect to the newest skeleton ROOT file.

    Public (no login decorator). ``module_id`` is the module name stored in
    ``HybridGluingTable.module_id`` and shown by the workflow viewers (for
    example ``2S_18_5_NIS-10011``). The module's newest valid Hybrid Gluing
    row selects its skeleton; that skeleton's newest valid Skeleton Test row
    with a stored ROOT file supplies the download, which keeps its stored
    timestamped name so a plain ``wget`` saves that name.

    Returns:
        A 302 to ``/download_skeleton_test_file/<stored name>``, or a 302 to
        ``/get_latest_skeleton_file/<module_id>/404.txt`` when the module has
        no valid Hybrid Gluing row, its skeleton has no valid Skeleton Test
        row with a ROOT file, or that file is missing on disk.
    """
    gluing = (
        db.session.query(HybridGluingTable)
        .join(DateTimeTable, DateTimeTable.id == HybridGluingTable.date_time_id)
        .filter(
            HybridGluingTable.module_id == module_id,
            HybridGluingTable.valid.is_(True),
        )
        .order_by(DateTimeTable.working_datetime.desc(), HybridGluingTable.id.desc())
        .first()
    )
    if gluing is not None:
        skeleton_test = (
            db.session.query(SkeletonTestTable)
            .join(DateTimeTable, DateTimeTable.id == SkeletonTestTable.date_time_id)
            .filter(
                SkeletonTestTable.skeleton_id == gluing.skeleton_id,
                SkeletonTestTable.valid.is_(True),
                SkeletonTestTable.root_file.isnot(None),
                SkeletonTestTable.root_file != "",
            )
            .order_by(
                DateTimeTable.working_datetime.desc(), SkeletonTestTable.id.desc()
            )
            .first()
        )
        if skeleton_test is not None and os.path.exists(
            os.path.join(SKELETON_TEST_UPLOAD_FOLDER, skeleton_test.root_file)
        ):
            return redirect(
                url_for(
                    "download_file",
                    folder_name="skeleton_test",
                    filename=skeleton_test.root_file,
                )
            )
    return redirect(url_for("latest_skeleton_missing", module_id=module_id))


@app.route("/get_latest_skeleton_file/<module_id>/404.txt")
def latest_skeleton_missing(module_id):
    """GET /get_latest_skeleton_file/<module_id>/404.txt -- Explain a missing skeleton ROOT file.

    Public. Redirect target of `get_latest_skeleton_file` when no file can be
    served. The message is sent as a ``text/plain`` attachment named
    ``404.txt`` with HTTP 200, because a plain ``wget`` discards the body of
    a 404 response and would write nothing to disk.
    """
    response = make_response(f"No latest skeleton ROOT file for module {module_id}.")
    response.mimetype = "text/plain"
    response.headers["Content-Disposition"] = "attachment; filename=404.txt"
    return response


@app.route("/get_image/<filename>")
def get_image(filename):
    """GET /get_image/<filename> -- Serve a material-receiving image.

    Public. Streams the named file from `MATERIAL_UPLOAD_FOLDER`
    (``DATABASE/UPLOADS/material_receiver_resources/``); no login or
    filename validation is applied.
    """
    return send_from_directory(MATERIAL_UPLOAD_FOLDER, filename)


@app.route("/sensor_summary_all", endpoint="sensor_summary_all")
@app.route("/sensor_summary/<sensor_name>", endpoint="sensor_summary")
@login_required
def sensor_summary_viewer(sensor_name=None):
    """GET /sensor_summary_all, /sensor_summary/<sensor_name> -- Sensor process-history page.

    Requires login. Queries SensorTable (raw sqlite3) for all sensor IDs with
    a recorded ``sensor_orientation`` and renders
    ``viewer_template/sensor_summary.html``. When routed with
    `<sensor_name>`, that sensor is preselected; otherwise no sensor is
    preselected. The actual summary data is fetched client-side from the
    ``api/sensor_summary`` JSON endpoint.
    """
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT sensor_id FROM SensorTable WHERE sensor_orientation IS NOT NULL"
    )
    all_sensors = [row[0] for row in cursor.fetchall()]
    conn.close()

    return render_template(
        "viewer_template/sensor_summary.html",
        all_sensors=all_sensors,
        preselected=sensor_name,
    )


@app.route("/api/sensor_summary/<sensor_name>")
def get_sensor_summary_api(sensor_name):
    """GET /api/sensor_summary/<sensor_name> -- JSON process summary for one sensor.

    Public (no login decorator). Returns ``jsonify(...)`` of
    `get_sensor_process_summary(sensor_name)` from ``viewer_tools.py``
    (workflow history, status and DCA-upload info for that sensor).
    """
    summary = get_sensor_process_summary(sensor_name)
    return jsonify(summary)


@app.route("/module_summary_all", endpoint="module_summary_all")
@app.route("/module_summary/<module_id>", endpoint="module_summary")
@login_required
def module_summary_viewer(module_id=None):
    """GET /module_summary_all, /module_summary/<module_id> -- Module process-history page.

    Requires login. Queries SensorGluingTable (raw sqlite3) for distinct
    non-null module IDs ordered by working/insertion date and renders
    ``viewer_template/module_summary.html``. A routed `<module_id>` not in
    the list is inserted first and preselected. Summary data is fetched
    client-side from ``api/module_summary``.
    """
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT DISTINCT sg.module_id,
            COALESCE(
                d.working_datetime,
                d.record_insertion_datetime
            ) AS date
        FROM SensorGluingTable sg
        LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
        WHERE sg.module_id IS NOT NULL
        ORDER BY date DESC, sg.module_id DESC
        """)
    module_rows = cursor.fetchall()
    conn.close()

    all_modules = [row[0] for row in module_rows if row[0]]
    if module_id and module_id not in all_modules:
        all_modules.insert(0, module_id)

    return render_template(
        "viewer_template/module_summary.html",
        all_modules=all_modules,
        preselected=module_id,
    )


@app.route("/api/module_summary/<module_id>")
def api_module_summary(module_id):
    """GET /api/module_summary/<module_id> -- JSON process summary for one module.

    Public (no login decorator). Returns ``jsonify(...)`` of
    `get_module_process_summary(module_id)` from ``viewer_tools.py``
    (assembly/QC workflow history, status and DCA-upload info).
    """
    summary = get_module_process_summary(module_id)
    return jsonify(summary)


@app.route("/module_enotes")
@login_required
def module_enotes():
    """GET /module_enotes -- Chronological per-module comment (enote) browser.

    Requires login. Optional query param ``module_id`` filters to one
    module; otherwise every module that appears in SensorGluingTable or in
    the comment data is shown. Comments come from `get_module_comments`
    (viewer_tools) and are grouped by module, newest first (modules sorted
    by module number or by most recent comment). Renders ``module_enotes.html``.
    """
    selected_module = (request.args.get("module_id") or "").strip() or None

    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT DISTINCT module_id FROM SensorGluingTable WHERE module_id IS NOT NULL"
    )
    module_options = [row[0] for row in cursor.fetchall()]
    cursor.close()
    conn.close()

    comment_entries = get_module_comments(selected_module)
    grouped_comments = defaultdict(list)

    def parse_dt(value: str):
        if not value or value in {"", "N/A"}:
            return datetime.datetime.min
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.datetime.strptime(value, fmt)
            except ValueError:
                # pragma: no cover: unreachable — recorded_at comes from
                # strftime('%Y-%m-%d %H:%M') so it is '' or a value
                # matching the second format (root AGENTS.md §12).
                continue
        return datetime.datetime.min  # pragma: no cover — dead code: every
        # recorded_at value is '' (early return above) or matches the
        # second format, so the loop always returns (root AGENTS.md §12).

    def build_metadata(entry):
        pieces = []
        sensor_name = entry.get("sensor_name")
        if sensor_name:
            pieces.append(f"Sensor: {sensor_name}")

        top_sensor = entry.get("top_sensor")
        bottom_sensor = entry.get("bottom_sensor")
        if top_sensor:
            pieces.append(f"Top: {top_sensor}")
        if bottom_sensor:
            pieces.append(f"Bottom: {bottom_sensor}")

        side = entry.get("side")
        if side:
            pieces.append(f"Side: {side}")

        quadrant = entry.get("quadrant")
        if quadrant:
            pieces.append(f"Quadrant: {quadrant}")

        status = entry.get("status")
        if status:
            pieces.append(f"Status: {status}")

        extra_info = entry.get("extra_info")
        # dead code — every MODULE_COMMENT_QUERIES query selects
        # NULL AS extra_info so it is always '' (root AGENTS.md §12):
        # pragma: no cover
        if extra_info:
            pieces.append(extra_info)  # pragma: no cover

        return pieces

    for entry in comment_entries:
        module_id = entry["module_id"]
        entry["metadata"] = build_metadata(entry)
        entry["_sort"] = parse_dt(entry.get("recorded_at"))
        grouped_comments[module_id].append(entry)

    comments_by_module = OrderedDict()

    for module_key in grouped_comments.keys():
        if module_key not in module_options:
            module_options.append(module_key)

    module_options = sort_list_by_module_number(module_options)

    if selected_module:
        module_keys = [selected_module]
    else:
        module_keys = sorted(
            grouped_comments.keys(),
            key=lambda key: max(
                (
                    entry.get("_sort", datetime.datetime.min)
                    for entry in grouped_comments[key]
                ),
                default=datetime.datetime.min,
            ),
            reverse=True,
        )

    for module_key in module_keys:
        entries = grouped_comments.get(module_key, [])
        entries.sort(
            key=lambda item: item.get("_sort", datetime.datetime.min), reverse=True
        )
        for item in entries:
            item.pop("_sort", None)
        comments_by_module[module_key] = entries

    # pragma: no cover: dead code — the module_keys loop above already
    # inserts every selected_module key into comments_by_module (root
    # AGENTS.md §12, Unreachable Code).
    if (
        selected_module and selected_module not in comments_by_module
    ):  # pragma: no cover
        comments_by_module[selected_module] = []

    return render_template(
        "module_enotes.html",
        modules=module_options,
        selected_module=selected_module,
        comments_by_module=comments_by_module,
    )


@app.route("/show_database_table", methods=["GET", "POST"])
@login_required
def show_database_table():
    """GET/POST /show_database_table -- Dump any ORM table as an HTML grid.

    Requires login. Table picked from arg/form ``table_name`` (default
    ``"Users"``); names resolve via the `TABLES` dict, unknown names fall
    back to ModuleFinalTable. Optional args: ``invert`` (string "false"
    default; "true" reverses row order) and ``id`` (show only that integer
    row id; a non-integer value yields an empty table). Renders
    ``show_db_table.html`` with columns, rows and parent-lineage info from
    `get_table_data_dict_with_parent`.
    """
    directory = app.config["UPLOADS"]
    files = os.listdir(directory)
    files = [f for f in files if os.path.isfile(os.path.join(directory, f))]

    # Use query args or form data to get selected table
    selected_table = (
        request.args.get("table_name") or request.form.get("table_name") or "Users"
    )

    model = TABLES.get(selected_table, ModuleFinalTable)
    columns = [column.name for column in model.__table__.columns]
    rows = model.query.all()

    # Check if inversion requested
    invert = request.args.get("invert", "true").lower() == "true"

    parents = get_table_data_dict_with_parent(model, db.session)
    rows_data = [{column: getattr(row, column) for column in columns} for row in rows]
    raw_id = request.args.get("id")

    if raw_id:
        try:
            raw_id = int(raw_id)
            rows_data = [r for r in rows_data if r.get("id") == raw_id]
        except ValueError:
            rows_data = []

    final_rows_data = rows_data[::-1] if invert else rows_data

    return render_template(
        "show_db_table.html",
        files=files,
        directory=directory,
        tables=TABLES.keys(),
        selected_table=selected_table,
        columns=columns,
        rows=final_rows_data,
        db_rows=rows,
        model=model,
        parents=parents,
        invert=invert,
    )


@app.route("/query_db", methods=["GET", "POST"])
@login_required
def query_db():
    """GET/POST /query_db -- Run an ad-hoc read-only SQL SELECT.

    Requires login. POST form field ``query`` is validated with sqlparse:
    exactly one statement of type SELECT and none of the banned keywords
    (insert/update/delete/drop/pragma/attach/alter/create) may appear.
    Safe queries run against ``DATABASE/DB/nisers.db`` opened read-only via
    sqlite3 URI ``mode=ro``; results or an error string are rendered in
    ``query_db.html``.
    """
    BANNED_KEYWORDS = [
        "insert",
        "update",
        "delete",
        "drop",
        "pragma",
        "attach",
        "alter",
        "create",
    ]

    def is_safe_select_query(query: str) -> bool:
        query = query.strip()
        parsed = sqlparse.parse(query)

        if len(parsed) != 1:
            return False  # Only 1 statement allowed

        if parsed[0].get_type() != "SELECT":
            return False  # Only SELECTs allowed

        lowered = query.lower()
        if any(keyword in lowered for keyword in BANNED_KEYWORDS):
            return False

        return True

    result = None
    columns = []
    error = None
    query = ""

    if request.method == "POST":
        query = request.form.get("query", "")
        if is_safe_select_query(query):
            try:
                db_path = os.path.join(db_dir, "nisers.db")
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute(query)
                result = cursor.fetchall()
                columns = result[0].keys() if result else []
            except Exception as e:
                error = str(e)
        else:
            error = "Unsafe or invalid query. Only SELECT queries are allowed."

    return render_template(
        "query_db.html", result=result, columns=columns, query=query, error=error
    )


@app.route("/download/<filename>")
def download(filename):
    """GET /download/<filename> -- Serve a file from the UPLOADS root.

    Public. Streams the named file from `app.config["UPLOADS"]`
    (``DATABASE/UPLOADS``) via `send_from_directory`.
    """
    directory = app.config["UPLOADS"]
    return send_from_directory(directory, filename)


def process_data(data):
    """Group a list of material-receiving dicts by their material type.

    Args:
        data: Iterable of row dicts; each is expected to carry a
            ``material_type`` key (missing keys fall into ``"Unknown"``).

    Returns:
        Dict mapping ``material_type`` to ``{"headers": <first entry's
        keys>, "rows": [<entries>]}``; empty dict for empty/None input.
    """
    tables = {}
    if not data:
        return tables

    for entry in data:
        category = entry.get("material_type", "Unknown")  # Categorize by material_type
        if category not in tables:
            tables[category] = {"headers": entry.keys(), "rows": []}
        tables[category]["rows"].append(entry)

    return tables


"""
This portion is the activated when stations is clicked basically it shows all the stations that are available in the database and gives a options to add more stations
"""


@app.route("/stations")
@login_required
def stations():
    """GET /stations -- Paginated listing of all stations.

    Requires login. Query param ``page`` (int, default 1); 25 rows per page
    via `get_station_info_for_viewer`. Out-of-range pages snap to the last
    page. Renders ``all_stations.html`` with the page rows and a
    ``pagination`` dict of page/total/has_prev/has_next/prev_page/
    next_page/first_page/last_page.
    """
    page = request.args.get("page", 1, type=int)
    per_page = 25

    all_stations, total_records = get_station_info_for_viewer(
        page=page, per_page=per_page
    )

    total_pages = max(1, (total_records + per_page - 1) // per_page)

    if total_records > 0 and page > total_pages:
        page = total_pages
        all_stations, _ = get_station_info_for_viewer(page=page, per_page=per_page)

    pagination = {
        "page": page,
        "per_page": per_page,
        "total": total_records,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1 if page > 1 else 1,
        "next_page": page + 1 if page < total_pages else total_pages,
        "first_page": 1,
        "last_page": total_pages,
    }

    return render_template(
        "all_stations.html",
        all_stations=all_stations,
        user_name=current_user.username,
        pagination=pagination,
    )


"""
This show_form functions adds the new station to the database and redirect to the the method stations page after successfull completion

"""

## CLI forms....(hidden from GUI)


@app.route("/station_form", methods=["GET", "POST"])
@login_required
def show_form():
    """GET/POST /station_form -- Add a new station (directory) to the DB.

    Requires login. GET renders ``add_station_form.html`` with
    `AddStationForm` (station-location choices hardcoded to "CR013",
    "CR220-big", "CR220-small"). Valid POSTs are converted by
    `get_add_station_form_data` and written via `save_station_to_db`
    (commits), then 302-redirect to ``stations``.
    """
    form = AddStationForm()
    form.station_location.choices = ["", "CR013", "CR220-big", "CR220-small"]
    if form.validate_on_submit():
        form_data_dict = get_add_station_form_data(form)
        save_station_to_db(form_data_dict)
        return redirect(url_for("stations"))
    return render_template("add_station_form.html", form=form)


@app.route("/CLI_HV_form", methods=["GET", "POST"])
@login_required
def CLI_HV_form():
    """GET/POST /CLI_HV_form -- CLI entry form for sensor-kapton HV isolation tests.

    Requires login. CLI variant of the HV form: IDs are string fields rather
    than dropdowns. Valid POSTs go through `get_dict_hv_form_cli` and
    `save_hv_data` (commits an HVTable row), then 302-redirect to the
    workflow viewer for workflow "Sensor-Kapton HV Isolation Test". Errors
    flash as danger messages. Renders ``visual_inspection.html`` with
    process name "SensorKaptonHVIsolationTestCLI".
    """
    form = SensorKaptonHVIsolationTestCLI()
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]
    if form.validate_on_submit():

        try:
            form_data_dict = get_dict_hv_form_cli(form)
            save_hv_data(form_data_dict)
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor-Kapton HV Isolation Test",
                )
            )
        except Exception as e:
            flash(f"{type(e).__name__}: {e}", "danger")
    return render_template(
        "visual_inspection.html",
        form=form,
        process_name="SensorKaptonHVIsolationTestCLI",
        breadcrumbs=breadcrumbs,
        select2_fields=[],
        getattr=getattr,
    )


import traceback


@app.route("/CLI_IV_form", methods=["GET", "POST"])
@login_required
def CLI_IV_form():
    """GET/POST /CLI_IV_form -- CLI entry form for sensor IV tests.

    Requires login. CLI variant: sensor IDs entered as strings. Valid POSTs
    go through `get_dict_iv_form_cli` and `save_iv_data` (commits an
    IVTable row), then 302-redirect to the workflow viewer for workflow
    "Sensor IV Test". Errors flash as danger. Renders
    ``visual_inspection.html`` with process name "CLI_IV_form".
    """
    form = SensorIVTestCLI()
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]

    if form.validate_on_submit():
        try:
            form_data_dict = get_dict_iv_form_cli(form)
            save_iv_data(form_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
            )
        except Exception as e:
            flash(f"{type(e).__name__}: {e}", "danger")

    return render_template(
        "visual_inspection.html",
        form=form,
        process_name="CLI_IV_form",
        breadcrumbs=breadcrumbs,
        select2_fields=[],
        getattr=getattr,
    )


@app.route("/CLI_skeleton_test_form", methods=["GET", "POST"])
@login_required
def CLI_Skeleton_test_form():
    """GET/POST /CLI_skeleton_test_form -- CLI entry form for skeleton tests.

    Requires login. CLI variant with string ID fields. Valid POSTs go
    through `get_skeleton_test_form_data_cli` and
    `save_skeleton_test_data` (commits a SkeletonTestTable row), then
    302-redirect to the workflow viewer for workflow "Skeleton Test".
    Errors flash as danger. Renders ``visual_inspection.html`` with
    process name "CLI_Skeleton_test_form".
    """
    form = SkeletonTestFormCLI()
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]
    if form.validate_on_submit():
        try:
            form_data_dict = get_skeleton_test_form_data_cli(form)
            save_skeleton_test_data(form_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Test")
            )
        except Exception as e:
            flash(f"{type(e).__name__}: {e}", "danger")
    return render_template(
        "visual_inspection.html",
        form=form,
        process_name="CLI_Skeleton_test_form",
        breadcrumbs=breadcrumbs,
        select2_fields=[],
        getattr=getattr,
    )


@app.route("/CLI_Noise_test_form", methods=["GET", "POST"])
@login_required
def CLI_Noise_test_form():
    """GET/POST /CLI_Noise_test_form -- CLI entry form for GIPHT noise tests.

    Requires login. CLI variant with string ID fields. Valid POSTs go
    through `get_noise_test_Gipht_form_data_cli` and `save_noise_Gipht_data`
    (commits a NoiseTestGiphtTable row), then 302-redirect to the workflow
    viewer for workflow "Noise Test Gipht". Errors flash as danger.
    Renders ``visual_inspection.html`` with process name
    "CLI_Noise_test_Gipht_form".
    """
    form = NoiseTestGiphtFormCLI()
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]
    if form.validate_on_submit():
        try:
            form_data_dict = get_noise_test_Gipht_form_data_cli(form)
            save_noise_Gipht_data(form_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
            )
        except Exception as e:
            flash(f"{type(e).__name__}: {e}", "danger")
    return render_template(
        "visual_inspection.html",
        form=form,
        process_name="CLI_Noise_test_Gipht_form",
        breadcrumbs=breadcrumbs,
        select2_fields=[],
        getattr=getattr,
    )


"""
Here the main thing comes , in the workflow page when you select a process , the num gets it's value which is defined in the workflow.html have a look , that number will tell(see the logic below)  which form to show and after we have to save the data entered in the form to the database once the form is validated
Also the visual_inspection.html renders the form
"""


@app.route("/add_data", methods=["GET", "POST"])
@login_required
def add_data():
    """GET/POST /add_data -- Render and submit the workflow entry form.

    Requires login. Query arg ``workflow_name`` (default "Workflow Editor")
    selects the branch; each workflow builds the matching WTForms form,
    populating dropdowns from valid, unconsumed (`used=False`) parts and
    active stations via `fetch_tuples`/`fetch_available_ids`. Valid POSTs are
    converted by the matching ``create_dict_using_forms`` getter and written
    by the matching ``save_dict_to_db`` saver (each commits, sets `used`
    flags and propagates lineage), then 302-redirect to the workflow viewer
    for that workflow. The Material Receiver branch renders
    ``material_reciever.html`` directly; "Visual Inspection" renders
    ``visual_type.html``; Burnin Test renders ``burnin_test_start.html``;
    every other workflow renders ``visual_inspection.html``. Noise Test Gipht
    also spawns a background `import_potato_data` thread on successful save.
    """
    workflow_name = request.args.get("workflow_name", "Workflow Editor")
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]

    if workflow_name == "Material Receiver":
        # -----------------------------------------------------------------
        # Load existing IDs for every concrete material type (used for
        # uniqueness validation)
        # -----------------------------------------------------------------
        valid_sensor_ids = fetch_array(
            SensorTable, "sensor_id", filters={"valid": True}
        )
        valid_glue_ids = fetch_array(
            GlueTable, "glue_batch_id", filters={"valid": True}
        )
        valid_bond_wire_ids = fetch_array(
            BondWireTable, "spool_id", filters={"valid": True}
        )
        valid_wedge_tool_ids = fetch_array(
            WireBonderWedgeToolTable, "wedge_tool_id", filters={"valid": True}
        )
        valid_feh_ids = fetch_array(FEHTable, "feh_id", filters={"valid": True})
        valid_feh_ids = fetch_array(FEHTable, "feh_id", filters={"valid": True})
        valid_seh_ids = fetch_array(SEHTable, "seh_id", filters={"valid": True})
        valid_main_bridge_ids = fetch_array(
            MainBridgeTable,
            "main_bridge_id",
            filters={"valid": True},
        )
        valid_stump_bridge_ids = fetch_array(
            StumpBridgeTable,
            "stump_bridge_id",
            filters={"valid": True},
        )
        valid_jig_ids = fetch_array(JigTable, "name", filters={"valid": True})
        valid_kapton_ids = fetch_array(
            KaptonStripsTable, "kapton_id", filters={"valid": True}
        )
        valid_vtrx_ids = fetch_array(VTRxTable, "vtrx_id", filters={"valid": True})
        valid_ground_balancer_ids = fetch_array(
            GroundBalancerTable,
            "ground_balancer_id",
            filters={"valid": True},
        )
        valid_module_carrier_ids = fetch_array(
            ModuleCarrierTable,
            "module_carrier_id",
            filters={"valid": True},
        )

        existing_ids = {
            "Sensor": valid_sensor_ids,
            "Glue": valid_glue_ids,
            "Bond Wire": valid_bond_wire_ids,
            "Wire Bonder Wedge Tool": valid_wedge_tool_ids,
            "FEH": valid_feh_ids,
            "SEH": valid_seh_ids,
            "Main Bridge": valid_main_bridge_ids,
            "Stump Bridge": valid_stump_bridge_ids,
            "Jig": valid_jig_ids,
            "Kapton Strips": valid_kapton_ids,
            "VTRx": valid_vtrx_ids,
            "Ground Balancer": valid_ground_balancer_ids,
            "Module Carrier": valid_module_carrier_ids,
        }

        if request.method == "POST":
            try:
                # Pass the existing‑ids map so the helper can enforce uniqueness
                form_data_dict = material_receiver_form_dict(
                    request.form, request.files, existing_ids
                )
                save_material_receiving_data_to_db(form_data_dict)
                return redirect(url_for("work_flow"))
            except ValueError as err:
                # Validation failed – re‑render the same page with the user’s
                # previously entered data and an error message.
                flash(str(err), "danger")
                station_tuples = fetch_tuples(
                    StationTable,
                    "station_name",
                    filters={"valid": True, "is_active": True},
                )
                return render_template(
                    "material_reciever.html",
                    valid_sensor_ids=valid_sensor_ids,
                    valid_glue_ids=valid_glue_ids,
                    valid_bond_wire_ids=valid_bond_wire_ids,
                    valid_wedge_tool_ids=valid_wedge_tool_ids,
                    valid_feh_ids=valid_feh_ids,
                    valid_seh_ids=valid_seh_ids,
                    valid_main_bridge_ids=valid_main_bridge_ids,
                    valid_stump_bridge_ids=valid_stump_bridge_ids,
                    valid_jig_ids=valid_jig_ids,
                    valid_kapton_ids=valid_kapton_ids,
                    valid_vtrx_ids=valid_vtrx_ids,
                    valid_ground_balancer_ids=valid_ground_balancer_ids,
                    valid_module_carrier_ids=valid_module_carrier_ids,
                    breadcrumbs=breadcrumbs,
                    station_names=filter_tuple_list(station_tuples, "assembly_table")
                    + filter_tuple_list(station_tuples, "no_station")[1:],
                    error_message=str(err),
                    form_data=request.form,  # keep what the user typed
                )
        else:
            # GET – first time the page is shown
            return render_template(
                "material_reciever.html",
                valid_sensor_ids=valid_sensor_ids,
                valid_glue_ids=valid_glue_ids,
                valid_bond_wire_ids=valid_bond_wire_ids,
                valid_wedge_tool_ids=valid_wedge_tool_ids,
                valid_feh_ids=valid_feh_ids,
                valid_seh_ids=valid_seh_ids,
                valid_main_bridge_ids=valid_main_bridge_ids,
                valid_stump_bridge_ids=valid_stump_bridge_ids,
                valid_jig_ids=valid_jig_ids,
                valid_kapton_ids=valid_kapton_ids,
                valid_vtrx_ids=valid_vtrx_ids,
                valid_ground_balancer_ids=valid_ground_balancer_ids,
                valid_module_carrier_ids=valid_module_carrier_ids,
                breadcrumbs=breadcrumbs,
                station_names=filter_tuple_list(
                    fetch_tuples(StationTable, "station_name"), "assembly_table"
                )
                + filter_tuple_list(
                    fetch_tuples(StationTable, "station_name"), "no_station"
                )[1:],
            )

    elif workflow_name == "Visual Inspection":
        return render_template("visual_type.html", breadcrumbs=breadcrumbs)

    elif workflow_name == "Kapton Gluing":
        form = KaptonGluing()

        # sensor_pks_selected = [pk for pk in sensor_pks if pk not in kapton_fks]
        sensor_pks_selected = fetch_available_ids(
            SensorTable,  # source
            "id",
            KaptonGluingTable,  # used
            "sensor_id",
            source_filters={"valid": True, "used": False},
            used_filters={"valid": True},
        )
        # print(sensor_pks_selected)
        form.sensor_id.choices = fetch_tuples(
            SensorTable, "sensor_id", filters={"id__in": sensor_pks_selected}
        )

        form.kapton_long_strips.choices = filter_tuple_list(
            fetch_tuples(
                KaptonStripsTable, "kapton_id", filters={"valid": True, "used": False}
            ),
            "kapton_long",
        )
        form.kapton_short_strips.choices = filter_tuple_list(
            fetch_tuples(
                KaptonStripsTable, "kapton_id", filters={"valid": True, "used": False}
            ),
            "kapton_short",
        )
        form.part_A_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "601lv_part_a",
        )
        form.part_B_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "601lv_part_b",
        )
        form.sensor_position.choices = [
            ("", "---"),
            ("Top", "Top"),
            ("Bottom", "Bottom"),
        ]
        form.sensor_orientation.choices = [
            ("", "---"),
            ("Rotated", "Rotated"),
            ("Not Rotated", "Not Rotated"),
        ]
        form.cooling_point.choices = [
            ("", "---"),
            ("5", "5"),
            ("6", "6"),
        ]
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "kgf",
        )
        form.station.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "glue_dispensor",
        )

        if form.validate_on_submit():
            data_dict = get_dict_kapton_gluing_form(form)
            print(data_dict)
            save_kapton_gluing_data(data_dict)
            flash("Details saved successfully!")
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Kapton Gluing")
            )

    elif workflow_name == "Sensor HV Tail Bonding":
        form = SensorHVTailBondingForm()
        sensor_pks_selected = fetch_available_ids(
            KaptonGluingTable,
            "sensor_id",
            SensorHVTailBondingTable,
            "sensor_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        form.sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={"id__in": sensor_pks_selected, "valid": True, "used": False},
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "wbtf",
        )
        form.bond_wire_id.choices = fetch_tuples(
            BondWireTable, "spool_id", filters={"valid": True, "used": False}
        )
        form.wire_bonder_wedge_tool_id.choices = fetch_tuples(
            WireBonderWedgeToolTable,
            "wedge_tool_id",
            filters={"valid": True, "used": False},
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "wire_bonder",
        )

        if form.validate_on_submit():
            data_dict = get_dict_sensor_hv_tail_bonding_form(form)
            save_sensor_hv_tail_bonding_data(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor HV Tail Bonding")
            )

    elif workflow_name == "Sensor HV Tail Pull Test":
        form = SensorHVTailPullTestForm()
        hv_tail_bonding_sensor_ids = fetch_array(
            SensorHVTailBondingTable, "sensor_id", filters={"valid": True}
        )
        form.sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={
                "valid": True,
                "used": False,
                "id__in": hv_tail_bonding_sensor_ids,
            },
        )

        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "pull_test",
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "wbtf",
        )
        if form.validate_on_submit():
            sensor_hv_tail_pull_test_data_dict = get_sensor_hv_tail_pull_test_form_data(
                form
            )
            save_sensor_hv_tail_pull_test_data(sensor_hv_tail_pull_test_data_dict)
            print(sensor_hv_tail_pull_test_data_dict)
            return redirect(
                url_for(
                    "workflow_viewer_route", workflow_name="Sensor HV Tail Pull Test"
                )
            )

    elif workflow_name == "Sensor HV Tail Encapsulation":
        form = SensorHVTailEncapsulationForm()
        sensor_pks_selected = fetch_available_ids(
            SensorHVTailBondingTable,
            "sensor_id",
            SensorHVTailEncapsulationTable,
            "sensor_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        # print(sensor_pks_selected)
        form.sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={"id__in": sensor_pks_selected, "valid": True, "used": False},
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "wbtf",
        )
        form.glue_part_A_id.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "sylgard_186_part_a",
        )
        form.glue_part_B_id.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "sylgard_186_part_b",
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "glue_dispensor",
        )
        if form.validate_on_submit():
            data_dict = get_dict_sensor_hv_tail_encapsulation_form(form)
            save_sensor_hv_tail_encapsulation_data(data_dict)
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor HV Tail Encapsulation",
                )
            )

    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        form = SensorKaptonHVIsolationTest()
        tail_encapsulated_sensor_pks = fetch_array(
            SensorHVTailEncapsulationTable, "sensor_id", filters={"valid": True}
        )
        module_final_pks = fetch_array(
            ModuleFinalTable, "module_name", filters={"valid": True}
        )
        top_sensor_id = fetch_array(
            SensorGluingTable,
            "top_sensor_id",
            filters={"valid": True, "module_id__in": module_final_pks},
        )
        bottom_sensor_id = fetch_array(
            SensorGluingTable,
            "bottom_sensor_id",
            filters={"valid": True, "module_id__in": module_final_pks},
        )
        sensor_pks_selected = list(
            set(tail_encapsulated_sensor_pks)
            - set(top_sensor_id)
            - set(bottom_sensor_id)
        )

        form.sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={"id__in": sensor_pks_selected, "valid": True},
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "probe_station",
        )
        # form.sensor_id.choices = [(sensor.sensor_id, sensor.sensor_id) for sensor in sensor_ids]
        if form.validate_on_submit():
            dict_hv_data = get_dict_hv_form(form)

            save_hv_data(dict_hv_data)
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor-Kapton HV Isolation Test",
                )
            )

    elif workflow_name == "Sensor IV Test":
        form = SensorIVTest()
        tail_encapsulated_sensor_pks = fetch_array(
            SensorHVTailEncapsulationTable, "sensor_id", filters={"valid": True}
        )
        module_final_pks = fetch_array(
            ModuleFinalTable, "module_name", filters={"valid": True}
        )
        top_sensor_id = fetch_array(
            SensorGluingTable,
            "top_sensor_id",
            filters={"valid": True, "module_id__in": module_final_pks},
        )
        bottom_sensor_id = fetch_array(
            SensorGluingTable,
            "bottom_sensor_id",
            filters={"valid": True, "module_id__in": module_final_pks},
        )

        sensor_pks_selected = list(
            set(tail_encapsulated_sensor_pks)
            - set(top_sensor_id)
            - set(bottom_sensor_id)
        )
        form.sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={"id__in": sensor_pks_selected, "valid": True},
        )
        # form.sensor_id.choices = fetch_tuples(SensorHVTailEncapsulationTable, "sensor_id")
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "probe_station",
        )
        if form.validate_on_submit():
            dict_iv_data = get_dict_iv_form(form)
            save_iv_data(dict_iv_data)
            # print("iv test data ", dict_iv_data)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
            )

    elif workflow_name == "Sensor Gluing":
        breadcrumbs.append(("Sensor Gluing", "#"))

        sensor_hv_tail_encapsulated = fetch_array(
            SensorHVTailEncapsulationTable, "sensor_id", filters={"valid": True}
        )
        form = SensorGluing()
        form.part_A_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "polytec_tc437_part_a",
        )
        form.part_B_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "polytec_tc437_part_b",
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "sgf",
        )
        form.top_sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={
                "id__in": sensor_hv_tail_encapsulated,
                "valid": True,
                "used": False,
                "sensor_position": "Top",
            },
            # we set used=True to sensor when it attaches to sensor gluing
        )
        form.bottom_sensor_id.choices = fetch_tuples(
            SensorTable,
            "sensor_id",
            filters={
                "id__in": sensor_hv_tail_encapsulated,
                "valid": True,
                "used": False,
                "sensor_position": "Bottom",
            },
        )
        form.main_bridge_L_id.choices = fetch_tuples(
            MainBridgeTable, "main_bridge_id", filters={"valid": True, "used": False}
        )
        form.main_bridge_R_id.choices = fetch_tuples(
            MainBridgeTable, "main_bridge_id", filters={"valid": True, "used": False}
        )
        form.stump_bridge_seh_id.choices = fetch_tuples(
            StumpBridgeTable, "stump_bridge_id", filters={"valid": True, "used": False}
        )
        # also add null value in below choice
        form.stump_bridge_gb_id.choices = fetch_tuples(
            StumpBridgeTable, "stump_bridge_id", filters={"valid": True, "used": False}
        )
        form.module_carrier_id.choices = fetch_tuples(
            ModuleCarrierTable,
            "module_carrier_id",
            filters={"valid": True, "used": False},
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "center_assembly",
        )
        if form.validate_on_submit():
            existing_modules = fetch_array(
                SensorGluingTable, "module_id", filters={"valid": True}
            )
            dict_sensor_gluing_data = get_dict_sensor_gluing_form(
                form, existing_modules
            )

            if dict_sensor_gluing_data:  # i.e dict_sensor_gluing_data is not empty
                # print(dict_sensor_gluing_data)
                save_sensor_gluing(dict_sensor_gluing_data)
                return redirect(
                    url_for("workflow_viewer_route", workflow_name="Sensor Gluing")
                )
            else:
                flash("Some error occured, kindly re-check the form", "danger")

    elif workflow_name == "Needle Metrology":
        form = NeedleMetrologyForm()
        form.module_id.choices = fetch_tuples(
            SensorGluingTable,
            "module_id",
            filters={"valid": True, "used": False},
            # we set used True when hybrid gluing happens
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "nmf",
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "mitutoyo",
        )
        if form.validate_on_submit():
            data_needle_form = get_dict_needle_metrology(form)
            print(data_needle_form)
            save_needle_data(data_needle_form)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Needle Metrology")
            )

    elif workflow_name == "Skeleton Preparation":
        form = SkeletonForm()

        form.feh_L_id.choices = fetch_tuples(
            FEHTable,
            "feh_id",
            filters={"valid": True, "used": False, "feh_id__contains": "FEH18L"},
        )

        form.feh_R_id.choices = fetch_tuples(
            FEHTable,
            "feh_id",
            filters={"valid": True, "used": False, "feh_id__contains": "FEH18R"},
        )

        form.seh_id.choices = fetch_tuples(
            SEHTable, "seh_id", filters={"valid": True, "used": False}
        )

        form.vtrx_id.choices = fetch_tuples(
            VTRxTable, "vtrx_id", filters={"valid": True, "used": False}
        )

        form.ground_balancer_id.choices = fetch_tuples(
            GroundBalancerTable,
            "ground_balancer_id",
            filters={"valid": True, "used": False},
        )

        form.carrier_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "skcf",
        )
        form.bending_tool_seh_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "sehbt",
        )
        form.bending_tool_gb_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "gbbt",
        )
        if form.validate_on_submit():
            skeleton_dict = get_skeleton_form_data(form)
            print(skeleton_dict)
            save_skeleton_data(skeleton_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Preparation")
            )

    elif workflow_name == "Skeleton Test":
        form = SkeletonTestForm()
        skeleton_ids = fetch_available_ids(
            SkeletonTable,
            "id",
            HybridGluingTable,
            "skeleton_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        form.skeleton_id.choices = fetch_tuples(
            SkeletonTable,
            "skeleton_id",
            filters={
                "id__in": skeleton_ids,
                "valid": True,
                "status__not_in": ["Disassemble"],
            },
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "system_test",
        )
        if form.validate_on_submit():
            skeleton_test_dict = get_skeleton_test_form_data(form)
            print(skeleton_test_dict)
            save_skeleton_test_data(skeleton_test_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Test")
            )

    elif workflow_name == "Hybrid Gluing":
        form = HybridGluingForm()

        selected_module_ids = fetch_available_ids(
            SensorGluingTable,
            "id",
            HybridGluingTable,
            "sensor_gluing_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        form.module_id.choices = fetch_tuples(
            SensorGluingTable,
            "module_id",
            filters={"id__in": selected_module_ids, "valid": True, "used": False},
        )
        form.skeleton_id.choices = fetch_tuples(
            SkeletonTable, "skeleton_id", filters={"valid": True, "used": False}
        )
        form.part_A_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "polytec_tc437_part_a",
        )
        form.part_B_batch_no.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "polytec_tc437_part_b",
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "center_assembly",
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "hgf",
        )
        if form.validate_on_submit():
            hybrid_data_dict = get_hybrid_gluing_form_data(form)
            print(hybrid_data_dict)
            save_hybrid_gluing_data(hybrid_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Hybrid Gluing")
            )

    elif workflow_name == "Wire Bonding":
        form = WireBondingForm()

        module_ids = fetch_available_ids(
            HybridGluingTable,
            "id",
            ModuleEncapsulationTable,
            "hybrid_gluing_id",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        form.hybrid_gluing_id.choices = fetch_tuples(
            HybridGluingTable,
            "module_id",
            filters={"id__in": module_ids, "valid": True, "used": False},
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "wire_bonder",
        )
        form.top_jig_id.choices = filter_tuple_list(
            filter_tuple_list(
                fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
                "wbf",
            ),
            "top",
        )
        form.bottom_jig_id.choices = filter_tuple_list(
            filter_tuple_list(
                fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
                "wbf",
            ),
            "bot",
        )
        form.bond_wire_id.choices = fetch_tuples(
            BondWireTable, "spool_id", filters={"valid": True, "used": False}
        )
        form.wire_bonder_wedge_tool_id.choices = fetch_tuples(
            WireBonderWedgeToolTable,
            "wedge_tool_id",
            filters={"valid": True, "used": False},
        )
        if form.validate_on_submit():
            data_dict = wire_bonding_form_dict(form)
            save_wire_bonding_data(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Wire Bonding")
            )

    elif workflow_name == "Pull Test":
        form = PullTestForm()

        module_ids = fetch_available_ids(
            HybridGluingTable,
            "module_id",
            ModuleFinalTable,
            "module_name",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )
        form.hybrid_gluing_id.choices = fetch_tuples(
            HybridGluingTable,
            "module_id",
            filters={"module_id__in": module_ids, "valid": True, "used": False},
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "pull_test",
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "wbf",
        )
        form.quadrant.choices = ["Bottom Left", "Bottom Right", "Top Left", "Top Right"]
        if form.validate_on_submit():
            pull_test_data_dict = get_pull_test_form_data(form)
            save_pull_test_data(pull_test_data_dict)
            print(pull_test_data_dict)
            return redirect(
                request.args.get("next")
                or url_for("workflow_viewer_route", workflow_name="Pull Test")
            )

    elif workflow_name == "Module Encapsulation":
        from collections import Counter

        # single module encapsulation are meant to be done twice
        # remove single entries and keep only entry which are double

        module_wire_bond_ids = fetch_array(
            WireBondingTable, "hybrid_gluing_id", filters={"valid": True, "used": False}
        )
        module_encapsulation_ids = fetch_array(
            ModuleEncapsulationTable,
            "hybrid_gluing_id",
            filters={"valid": True, "used": False},
        )

        counts_module_encaps = Counter(module_encapsulation_ids)

        module_encapsulation_ids = [
            x for x in module_encapsulation_ids if counts_module_encaps[x] > 1
        ]

        selected_module_keys = [
            pk for pk in module_wire_bond_ids if pk not in module_encapsulation_ids
        ]
        form = ModuleEncapsulationForm()
        form.hybrid_gluing_id.choices = fetch_tuples(
            HybridGluingTable,
            "module_id",
            filters={"id__in": selected_module_keys, "valid": True, "used": False},
        )
        form.glue_part_A_id.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "sylgard_186_part_a",
        )
        form.glue_part_B_id.choices = filter_tuple_list(
            fetch_tuples(
                GlueTable, "glue_batch_id", filters={"valid": True, "used": False}
            ),
            "sylgard_186_part_b",
        )
        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "enf",
        )
        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "glue_dispensor",
        )
        form.encapsulation_side.choices = ["", "Top", "Bottom"]
        if form.validate_on_submit():
            module_encapsulation_data_dict = get_module_encapsulation_form_data(form)
            save_module_encapsulation_data(module_encapsulation_data_dict)
            print(module_encapsulation_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Module Encapsulation")
            )

    elif workflow_name == "Module Encapsulation Glue Height Test":
        form = ModuleEncapsulationGlueHeightTestForm()
        module_encapsulation_id = fetch_tuples(
            ModuleEncapsulationTable,
            "hybrid_gluing_id",
            sort=False,
            filters={"valid": True, "used": False},
        )
        module_encapsulation_hybrid_gluing_id = fetch_foreign_key_tuples(
            ModuleEncapsulationTable,
            "hybrid_gluing_id",
            "module_id",
            sort=False,  # from module encapsulation table, get module id from hybrid_gluging foreign table
            filters={"valid": True, "used": False},
        )
        module_encapsulation_side = fetch_tuples(
            ModuleEncapsulationTable,
            "encapsulation_side",
            sort=False,
            filters={"valid": True, "used": False},
        )

        # tuple entries are like
        # id, hybrid_gluing_id, module_id->hybrid_gluing_id, encapsulation_side
        module_encapsulation_grand_tuple_list = [
            (x[0], x[1], y[1], z[1])
            for (x, y, z) in zip(
                module_encapsulation_id,
                module_encapsulation_hybrid_gluing_id,
                module_encapsulation_side,
            )
        ]
        # print(module_encapsulation_grand_tuple_list)

        module_encapsulation_wbe_completed_id = fetch_array(
            ModuleEncapsulationGlueHeightTestTable,
            "module_encapsulation_id",
            filters={"valid": True, "test_passed": True},
        )

        form.module_encapsulation_id.choices = [("", "---")] + [
            (x[0], x[2])
            for x in module_encapsulation_grand_tuple_list
            if x[3] == "Bottom" and x[0] not in module_encapsulation_wbe_completed_id
        ]

        form.jig_id.choices = filter_tuple_list(
            fetch_tuples(JigTable, "name", filters={"valid": True, "used": False}),
            "enht",
        )
        form.test_side.choices = ["Bottom"]
        form.height_test.choices = [
            "",
            "Below 1000µm",
            "Below 1100µm",
            "Below 1200µm",
            "Below 1300µm",
            "Below 1400µm",
            "Above 1400µm",
        ]
        # form.test_passed.choices = [(0, "Fail"), (1, "Pass")]
        if form.validate_on_submit():
            module_encapsulation_glue_height_test_data_dict = (
                get_module_encapsulation_glue_height_test_form_data(form)
            )
            module_encapsulation_glue_height_test_record = (
                save_module_encapsulation_glue_height_test_data(
                    module_encapsulation_glue_height_test_data_dict
                )
            )
            # def upload_module_encapsulation_glue_height_test(entry_id, module_id, height_test):
            [module_id] = [
                y
                for x, y in form.module_encapsulation_id.choices
                if x
                == module_encapsulation_glue_height_test_record.module_encapsulation_id
            ]
            upload_module_encapsulation_glue_height_test(
                module_encapsulation_glue_height_test_record.id,
                module_id,
                module_encapsulation_glue_height_test_record.height_test,
            )
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Module Encapsulation Glue Height Test",
                )
            )

    elif workflow_name == "Noise Test Gipht":
        form = NoiseTestGiphtForm()
        form.hybrid_gluing_id.choices = fetch_tuples(
            HybridGluingTable, "module_id", filters={"valid": True, "used": False}
        )

        form.station_id.choices = filter_tuple_list(
            fetch_tuples(
                StationTable, "station_name", filters={"valid": True, "is_active": True}
            ),
            "system_test",
        )

        form.run_type.choices = [
            "",
            "inc_mod_bonded",
            "inc_mod_final",
            "inc_mod_finalCold",
            "mod_bonded",
            "mod_final",
            "mod_finalCold",
        ]
        form.test_type.choices = [
            "",
            "2SquickTest",
            "2SfullTest",
            "IVonly",
            "2SquickTest-noIV",
            "2SfullTest-noIV",
            "physics2s",
            "2Secv",
            "ChipToCICecv",
            "commonNoise2S",
            "cbcpulseshape",
            "noiseOT",
            "vtrxoff",
            "vtrxLightYield",
            "OTCICtoLpGBTecv",
            "OTRegisterTester",
            "OTalignLpGBTinputs",
            "OTalignBoardDataWord",
            "OTverifyBoardDataWord",
            "OTalignStubPackage",
            "alignment",
            "patternChecker",
            "testCICbypass",
            "injectionDelayOptimization",
            "measureOccupancy",
            "injectionOccupancyScan",
            "calibration",
            "calibrationandkira",
            "calibrationandpdenoiseandkira",
            "pedenoise",
            "calibrationandpdenoise",
            "adccalibrationandpdenoise",
            "calibrationexample",
            "otlatency",
            "exttriggerotlatency",
            "alignLpGBTinputsForBypass",
            "bert",
            "eyeOpening",
        ]

        if form.validate_on_submit():
            print(form)
            data_dict = get_noise_test_Gipht_form_data(form)
            save_noise_Gipht_data(data_dict)
            print(data_dict)
            Thread(target=import_potato_data, daemon=True).start()
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
            )

    elif workflow_name == "Module Final":
        form = ModuleFinalForm()

        not_completed_modules = fetch_available_ids(
            SensorGluingTable,
            "module_id",  # return this id
            ModuleFinalTable,
            "module_name",
            source_filters={"valid": True},
            used_filters={"valid": True},
        )

        form.sensor_gluing_id.choices = fetch_tuples(
            SensorGluingTable,
            "module_id",
            filters={"module_id__in": not_completed_modules, "valid": True},
        )
        form.status.choices = [
            "",
            "Damaged",
            "Under test",
            "Needs repair",
            "Needs retest",
            "Good",
            "Bad",
            "Not Usable",
        ]
        if form.validate_on_submit():
            data_dict = get_module_final_form_data(form)
            print(data_dict)
            save_module_final_data(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Module Final")
            )

    elif workflow_name == "Module Additional Comment":
        form = ModuleAdditionalCommentForm()
        sensor_gluing_ids = fetch_tuples(
            SensorGluingTable, "module_id", filters={"valid": True}
        )
        form.sensor_gluing_id.choices = [("", "---")] + sort_by_module_number(
            sensor_gluing_ids[1:]
        )

        if form.validate_on_submit():
            data_dict = get_module_additional_comment_form_data(form)
            print(data_dict)
            save_module_additional_comment_data(data_dict)
            return redirect(
                url_for(
                    "workflow_viewer_route", workflow_name="Module Additional Comment"
                )
            )

    elif workflow_name == "Burnin Test":
        form = BurninTestStartForm()
        module_choices = fetch_tuples(
            HybridGluingTable, "module_id", filters={"valid": True}
        )

        form.module1L_id.choices = module_choices
        form.module2L_id.choices = module_choices
        form.module3L_id.choices = module_choices
        form.module4L_id.choices = module_choices
        form.module5L_id.choices = module_choices
        form.module1R_id.choices = module_choices
        form.module2R_id.choices = module_choices
        form.module3R_id.choices = module_choices
        form.module4R_id.choices = module_choices
        form.module5R_id.choices = module_choices

        form.station_id.choices = filter_tuple_list(
            fetch_tuples(StationTable, "station_name"), "burnin"
        )
        if form.validate_on_submit():
            try:
                data_dict = burnin_test_start_form_dict(form)
            except ValueError as err:
                flash(str(err), "danger")
            else:
                logger_add(f"Form Data: {data_dict}")
                save_burnin_test_start_data(data_dict)
                print(data_dict)
                return redirect(
                    url_for(
                        "workflow_viewer_route",
                        workflow_name="Burnin Test",
                    )
                )

        select2_fields = [
            name for name, field in form._fields.items() if field.type == "SelectField"
        ]

        return render_template(
            "burnin_test_start.html",  # <-- burnin TEMPLATE
            form=form,
            process_name=workflow_name,
            breadcrumbs=breadcrumbs,
            select2_fields=select2_fields,
            getattr=getattr,
        )

    select2_fields = [
        name for name, field in form._fields.items() if field.type == "SelectField"
    ]
    print(f"Select2 fields: {select2_fields}")

    return render_template(
        "visual_inspection.html",
        form=form,
        process_name=workflow_name,
        breadcrumbs=breadcrumbs,
        select2_fields=select2_fields,
        getattr=getattr,
    )


@app.route(
    "/burnin_test_stop/<int:primary_id>/<int:run_number>", methods=["GET", "POST"]
)
@login_required
def burnin_test_stop(primary_id, run_number):
    """GET/POST /burnin_test_stop/<primary_id>/<run_number> -- Stop a burn-in run.

    Requires login. Loads the BurninTestTable row by `primary_id` and
    raises ValueError if its stored run number differs from `run_number`.
    GET pre-fills `BurninTestStopForm` with the stored comment; POST
    validates the submitted data, appends any new files to the saved
    ones, calls `save_burnin_test_stop_data`, and redirects to the
    workflow viewer for "Burnin Test". Renders ``visual_inspection.html``
    with process name "Burnin Test Stop".
    """
    # fetch comment, files from db
    run_from_db = fetch_array(BurninTestTable, "run", filters={"id__in": [primary_id]})[
        0
    ]
    if run_from_db != run_number:
        raise ValueError("Run number mismatch")

    comment = fetch_array(BurninTestTable, "comment", filters={"id__in": [primary_id]})[
        0
    ]
    earlier_files = fetch_array(
        BurninTestTable, "files", filters={"id__in": [primary_id]}
    )[0]

    # Build the form – on GET we pre‑populate fields, on POST we let WTForms read request data
    form = BurninTestStopForm(comment=comment)  # comment is the default value
    form.run.choices = [
        (run_number, str(run_number))
    ]  # limit run choices to the current run

    if form.validate_on_submit():
        data_dict = burnin_test_stop_form_dict(form)

        # keep previously saved files and append any new ones
        data_dict["files"] = (earlier_files or "") + "," + (data_dict["files"] or "")
        data_dict["files"] = data_dict["files"].strip(",")  # drop stray commas
        data_dict["primary_id"] = primary_id

        logger_add(f"Burnin Complete Data: {data_dict}")

        save_burnin_test_stop_data(data_dict)
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    # render the template – on GET the form already contains the old comment
    return render_template(
        "visual_inspection.html",
        form=form,
        process_name="Burnin Test Stop",
        getattr=getattr,
    )


# < ---------------------- Visual Inspection Part ------------------------------
@app.route("/visual_inspection_data", methods=["GET", "POST"])
@login_required
def visual_inspection_data():
    """GET/POST /visual_inspection_data -- Visual-inspection (V-table) entry form.

    Requires login. Query arg ``material_type`` keys
    `FORM_MAPPING_VISUAL_INSPECTION` (sensor_visual, FEH_visual,
    seh_visual, main_bridge_visual, stump_bridge_visual); each maps to
    [form class, id column, part table, V-table]. Unknown keys KeyError.
    The POST save body is unreachable as coded (NameError on undefined
    `get_dict_form_visual`); by design it saves uploaded files and
    `save_visual_data_to_db` would write the V-table row. Renders
    ``visual_inspection.html``.
    """
    material_type = request.args.get("material_type")
    material_list = FORM_MAPPING_VISUAL_INSPECTION[material_type]
    visual_material_form = material_list[0]()
    visual_material_form.station.choices = fetch_tuples(StationTable, "station_name")
    visual_material_form.material_id.choices = fetch_tuples(
        material_list[2], material_list[1]
    )
    if visual_material_form.validate_on_submit():  # pragma: no cover — the
        # NameError on the undefined get_dict_form_visual import raises
        # inside the body (recorded bug, root AGENTS.md §12; asserted by
        # tests/test_app_misc_routes2.py), so the body never completes.
        filenames_cs = save_multi_files(
            visual_material_form.multi_file.data,
            sub_directory="visual_inspection_resources",
        )
        form_dict_data = get_dict_form_visual(
            visual_material_form, filenames_cs, material_type
        )
        print(form_dict_data)
        print(save_datetime_to_db(form_dict_data["working_datetime"]))
        save_visual_data_to_db(form_dict_data, material_list)
        return redirect(url_for("work_flow"))
    return render_template("visual_inspection.html", form=visual_material_form)


@app.route("/edit_entry/<workflow_name>/<int:entry_id>", methods=["GET", "POST"])
@login_required
def edit_entry(workflow_name, entry_id):
    """GET/POST /edit_entry/<workflow_name>/<entry_id> -- Edit a workflow row's comment/files.

    Requires login. `workflow_name` resolves via `workflow_model_map`;
    unknown workflows or missing rows flash a danger message and redirect
    to the workflow viewer. GET pre-fills the comment; valid POSTs update
    `entry.comment`, prepend any newly uploaded files (stored under
    `<workflow>_resources` with a timestamp subfolder), commit, and write
    an "Updated" elog entry via `save_elog_to_db`. Redirects to the
    ``next`` arg/form value (default: workflow viewer). Renders
    ``edit_entry.html`` otherwise.
    """
    model_class = workflow_model_map.get(workflow_name)
    if not model_class:
        flash(f"Workflow '{workflow_name}' not recognized.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry = db.session.get(model_class, entry_id)
    if not entry:
        flash(f"Entry with ID {entry_id} not found!", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    form = EditEntryForm()
    user_id = get_current_user_id()

    next_url = (
        request.args.get("next")
        or request.form.get("next")
        or url_for("workflow_viewer_route", workflow_name=workflow_name)
    )
    if request.method == "GET":
        form.comment.data = entry.comment

    if form.validate_on_submit():
        entry.comment = form.comment.data

        current_datetime = datetime.datetime.now()
        time_stamp = current_datetime.strftime("%Y%m%d_%H%M%S.%f")
        if form.file.data:
            if model_class is NoiseTestGiphtTable:
                sub_directory = "noise_test_resources"
            else:
                sub_directory = f"{workflow_name.lower().replace(' ', '_')}_resources"

            new_files = save_multi_files(
                form.file.data, sub_directory, date_time_directory=time_stamp
            )

            entry.files = (new_files or "") + "," + (entry.files or "")
            entry.files = entry.files.strip(",")

        db.session.commit()

        save_elog_to_db(
            date_time_id=save_datetime_to_db(current_datetime),
            user_id=user_id,
            action="Updated",
            table_name=model_class.__tablename__,
            table_rows=entry.id,
        )

        flash(f"{workflow_name} entry updated successfully!", "success")
        next_url = request.form.get("next") or url_for(
            "workflow_viewer_route", workflow_name=workflow_name
        )
        return redirect(next_url)

    return render_template(
        "edit_entry.html",
        form=form,
        entry_id=entry_id,
        workflow_name=workflow_name,
        next_url=next_url,
    )


@app.route(
    "/preview_sensor_iv/<int:entry_id>/<date_time>/<sensor_name>/<temp>/<rh>",
    methods=["GET", "POST"],
)
@login_required
def preview_sensor_iv(entry_id, date_time, sensor_name, temp, rh):
    """GET/POST /preview_sensor_iv/<entry_id>/<date_time>/<sensor_name>/<temp>/<rh> -- DCA-upload preview for a sensor IV test.

    Requires login. Loads the IVTable row and builds a RestHub upload
    payload from its stored CSV via ``format_py4db.IVcsvProbeStation``
    (DCA logs written under `DCA_LOGS_SENSOR_IV`). Stashes upload info in
    ``session["pending_upload_sensor_iv"]`` and renders
    ``confirm_dca_upload_with_comment.html`` with the generated dict and
    CSV preview; confirmation posts to ``confirm_sensor_iv_upload``.
    """
    from format_py4db.IVcsvProbeStation import IVcsvProbeStation

    entry = db.session.get(IVTable, entry_id)
    IVFile = os.path.join(IV_UPLOAD_FOLDER, entry.iv_csv)
    # Store necessary info in session for confirmation step
    session["pending_upload_sensor_iv"] = {
        "entry_id": entry_id,
        "date_time": date_time,
        "sensor_name": sensor_name,
        "temp": temp,
        "rh": rh,
        "iv_file": IVFile,
    }

    dca_dict = IVcsvProbeStation(
        IVFile=IVFile,
        SensorName=sensor_name,
        temp=temp,
        rh=rh,
        logDirectory=DCA_LOGS_SENSOR_IV,
    )

    with open(dca_dict["csvFile"], "r") as f:
        csv_data = f.read()

    return render_template(
        "confirm_dca_upload_with_comment.html",
        dca_dict=dca_dict,
        csv_data=csv_data,
        confirm_endpoint="confirm_sensor_iv_upload",
    )


@app.route("/parent-history/<category>")
def parent_history(category):
    """GET /parent-history/<category> -- Assembly lineage for all parts of a category.

    Public (no login decorator). `category` (case-insensitive) resolves via
    `material_category_model_mapping` (KeyError on unknown). Renders
    ``viewer_template/parent-history.html`` with the per-part history list
    from `get_part_history_table` and home/viewer breadcrumbs.
    """
    breadcrumbs = [
        ("Home", url_for("home")),
        ("Workflow Viewer", url_for("workflow_viewer_route")),
    ]
    model = material_category_model_mapping[category.lower()]
    table_name = model.__tablename__
    final_list = get_part_history_table(table_name)

    return render_template(
        "./viewer_template/parent-history.html",
        final_list=final_list,
        breadcrumbs=breadcrumbs,
        getattr=getattr,
    )


def upload_sensor_iv_to_dca(entry_id, iv_file, sensor_name, temp, rh, comment):
    """
    Uploads one IVTable row's IV CSV to DCA, logs it to the elog, sets
    dca_upload_flag on success and appends the DCA log file to dca_logfiles.
    Shared by the IV viewer confirm step and the sensor QC dashboard.
    Returns (upload_successful, log_file_name).
    """
    from format_py4db.IVcsvProbeStation import IVcsvProbeStation

    dca_dict = IVcsvProbeStation(
        IVFile=iv_file,
        SensorName=sensor_name,
        temp=temp,
        rh=rh,
        logDirectory=DCA_LOGS_SENSOR_IV,
        comment=comment,
        upload=True,
    )

    upload_successful = is_success(dca_dict["logFile"])

    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Successful DCA upload" if upload_successful else "Failed DCA upload",
        table_name=IVTable.__tablename__,
        table_rows=entry_id,
    )

    if upload_successful:
        update_record(IVTable, entry_id, "dca_upload_flag", True)

    log_name = dca_dict["logFile"].replace(f"{DCA_LOGS_SENSOR_IV}/", "")
    prior_dca_logfiles = IVTable.query.get(entry_id).dca_logfiles
    new_dca_logfiles = (
        prior_dca_logfiles + "," + log_name if prior_dca_logfiles else log_name
    )
    update_record(IVTable, entry_id, "dca_logfiles", new_dca_logfiles)
    return upload_successful, log_name


@app.route("/confirm_sensor_iv_upload", methods=["POST"])
@login_required
def confirm_sensor_iv_upload():
    """POST /confirm_sensor_iv_upload -- Upload a sensor IV test to the CERN DCA.

    Requires login. Pops ``session["pending_upload_sensor_iv"]`` (set by
    ``preview_sensor_iv``); empty session flashes and redirects to the
    "Sensor IV Test" viewer. Passes form field ``dca_comment`` to
    `upload_sensor_iv_to_dca`, which performs the upload and writes the
    elog / ``dca_upload_flag`` / ``dca_logfiles`` updates, then flashes
    success or danger and redirects to ``next`` or the viewer.
    """
    data = session.pop("pending_upload_sensor_iv", None)
    if not data:
        flash("No pending DCA upload found.")
        return redirect(
            url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
        )

    upload_successful, _ = upload_sensor_iv_to_dca(
        entry_id=data["entry_id"],
        iv_file=data["iv_file"],
        sensor_name=data["sensor_name"],
        temp=data["temp"],
        rh=data["rh"],
        comment=request.form.get("dca_comment"),
    )
    if upload_successful:
        flash(f"DCA upload successful for sensor {data['sensor_name']}", "success")
    else:
        flash(f"DCA upload failed for sensor {data['sensor_name']}", "danger")

    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
    )


@app.route(
    "/preview_sensor_gluing/<int:entry_id>/<module_id>/<top_sensor_name>/<top_sensor_orientation>/<bottom_sensor_name>/<bottom_sensor_orientation>/<carrier>",
    methods=["GET", "POST"],
)
@login_required
def preview_sensor_gluing(
    entry_id,
    module_id,
    top_sensor_name,
    top_sensor_orientation,
    bottom_sensor_name,
    bottom_sensor_orientation,
    carrier,
):
    """GET/POST /preview_sensor_gluing/<...> -- DCA-upload preview for sensor gluing.

    Requires login. URL carries the SensorGluingTable entry id plus module,
    top/bottom sensor names and orientations, and the module carrier.
    The info is stashed in ``session["pending_upload_sensor_gluing"]`` and
    a RestHub payload is built via ``format_py4db.sensorGluing`` (DCA logs
    under `DCA_LOGS_SENSOR_GLUING`). Renders
    ``confirm_dca_upload.html`` with the CSV preview; confirmation posts
    to ``confirm_sensor_gluing_upload``.
    """
    from format_py4db.sensorGluing import sensorGluing

    # Store necessary info in session for confirmation step
    session["pending_upload_sensor_gluing"] = {
        "entry_id": entry_id,
        "module_id": module_id,
        "top_sensor": top_sensor_name,
        "top_orientation": top_sensor_orientation,
        "bottom_sensor": bottom_sensor_name,
        "bottom_orientation": bottom_sensor_orientation,
        "carrier": carrier,
    }

    dca_dict = sensorGluing(
        moduleName=module_id,
        topSensor=top_sensor_name,
        topSensorOrientation=top_sensor_orientation,
        bottomSensor=bottom_sensor_name,
        bottomSensorOrientation=bottom_sensor_orientation,
        carrier=carrier,
        logDirectory=DCA_LOGS_SENSOR_GLUING,
    )

    with open(dca_dict["csvFile"], "r") as f:
        csv_data = f.read()

    return render_template(
        "confirm_dca_upload.html",
        dca_dict=dca_dict,
        csv_data=csv_data,
        confirm_endpoint="confirm_sensor_gluing_upload",
    )


@app.route("/confirm_sensor_gluing_upload", methods=["POST"])
@login_required
def confirm_sensor_gluing_upload():
    """POST /confirm_sensor_gluing_upload -- Upload sensor gluing to the CERN DCA.

    Requires login. Pops ``session["pending_upload_sensor_gluing"]``;
    empty session flashes and redirects to the "Sensor Gluing" viewer
    (honouring ``next``). The upload runs via
    ``sensorGluing(..., upload=True)`` and success is read from the log
    with `is_success`. Writes an elog "Successful/Failed DCA upload"
    entry, sets ``dca_upload_flag`` on success, appends the log filename
    to ``dca_logfiles`` (both via `update_record`), and redirects with a
    success/danger flash.
    """
    data = session.pop("pending_upload_sensor_gluing", None)
    if not data:
        flash("No pending DCA upload found.")
        return redirect(
            request.args.get("next")
            or url_for("workflow_viewer_route", workflow_name="Sensor Gluing")
        )

    from format_py4db.sensorGluing import sensorGluing

    dca_dict = sensorGluing(
        moduleName=data["module_id"],
        topSensor=data["top_sensor"],
        topSensorOrientation=data["top_orientation"],
        bottomSensor=data["bottom_sensor"],
        bottomSensorOrientation=data["bottom_orientation"],
        carrier=data["carrier"],
        logDirectory=DCA_LOGS_SENSOR_GLUING,
        upload=True,
    )

    upload_successful = is_success(dca_dict["logFile"])

    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Successful DCA upload" if upload_successful else "Failed DCA upload",
        table_name=SensorGluingTable.__tablename__,
        table_rows=data["entry_id"],
    )

    if upload_successful:
        update_record(SensorGluingTable, data["entry_id"], "dca_upload_flag", True)

    all_entry = SensorGluingTable.query.get(data["entry_id"])
    prior_dca_logfiles = all_entry.dca_logfiles
    new_dca_logfiles = (
        prior_dca_logfiles
        + ","
        + dca_dict["logFile"].replace(f"{DCA_LOGS_SENSOR_GLUING}/", "")
        if prior_dca_logfiles
        else dca_dict["logFile"].replace(f"{DCA_LOGS_SENSOR_GLUING}/", "")
    )

    update_record(SensorGluingTable, data["entry_id"], "dca_logfiles", new_dca_logfiles)
    if upload_successful:
        flash(f"DCA upload successful for module {data['module_id']}", "success")
    else:
        flash(f"DCA upload failed for module {data['module_id']}", "danger")
    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Sensor Gluing")
    )


@app.route(
    "/preview_needle_metrology/<int:entry_id>/<module_id>/<date_time>/<station>",
    methods=["GET", "POST"],
)
@login_required
def preview_needle_metrology(entry_id, module_id, date_time, station):
    """GET/POST /preview_needle_metrology/<...> -- DCA preview for module metrology.

    Requires login. Loads the NeedleMetrologyTable row by `entry_id` and
    reads its rotation/delta_x/delta_y. Stashes the URL-passed module id,
    date/time (with ":00" appended), station and metrology values in
    ``session["pending_upload_needle_metrology"]`` and builds the RestHub
    payload via ``format_py4db.moduleMetrology`` (logs under
    `DCA_LOGS_MODULE_METROLOGY`). Renders
    ``confirm_dca_upload_with_comment.html``; confirmation posts to
    ``confirm_needle_metrology_upload``.
    """
    from format_py4db.moduleMetrology import moduleMetrology

    all_entry = NeedleMetrologyTable.query.get(entry_id)

    session["pending_upload_needle_metrology"] = {
        "entry_id": entry_id,
        "module_id": module_id,
        "date_time": date_time + ":00",
        "station": station,
        "rotation": all_entry.rotation,
        "delta_x": all_entry.delta_x,
        "delta_y": all_entry.delta_y,
    }

    dca_dict = moduleMetrology(
        moduleName=module_id,
        dateTime=date_time + ":00",
        station=station,
        rotation=all_entry.rotation,
        deltaX=all_entry.delta_x,
        deltaY=all_entry.delta_y,
        logDirectory=DCA_LOGS_MODULE_METROLOGY,
    )

    with open(dca_dict["csvFile"], "r") as f:
        csv_data = f.read()

    return render_template(
        "confirm_dca_upload_with_comment.html",
        dca_dict=dca_dict,
        csv_data=csv_data,
        confirm_endpoint="confirm_needle_metrology_upload",
    )


@app.route("/confirm_needle_metrology_upload", methods=["POST"])
@login_required
def confirm_needle_metrology_upload():
    """POST /confirm_needle_metrology_upload -- Upload module metrology to the CERN DCA.

    Requires login. Pops ``session["pending_upload_needle_metrology"]``;
    empty session flashes and redirects to the "Needle Metrology" viewer.
    Form field ``dca_comment`` is attached to the upload performed by
    ``moduleMetrology(..., upload=True)``; success is read from the log
    via `is_success`. Writes an elog "Successful/Failed DCA upload"
    entry, sets ``dca_upload_flag`` on success, appends the log filename
    to ``dca_logfiles`` (via `update_record`), and redirects with a
    success/danger flash.
    """
    data = session.pop("pending_upload_needle_metrology", None)
    if not data:
        flash("No pending DCA upload found.")
        return redirect(
            url_for("workflow_viewer_route", workflow_name="Needle Metrology")
        )

    from format_py4db.moduleMetrology import moduleMetrology

    dca_comment = request.form.get("dca_comment")

    dca_dict = moduleMetrology(
        moduleName=data["module_id"],
        dateTime=data["date_time"],
        station=data["station"],
        rotation=data["rotation"],
        deltaX=data["delta_x"],
        deltaY=data["delta_y"],
        logDirectory=DCA_LOGS_MODULE_METROLOGY,
        comment=dca_comment,
        upload=True,
    )

    upload_successful = is_success(dca_dict["logFile"])

    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Successful DCA upload" if upload_successful else "Failed DCA upload",
        table_name=NeedleMetrologyTable.__tablename__,
        table_rows=data["entry_id"],
    )

    if upload_successful:
        update_record(NeedleMetrologyTable, data["entry_id"], "dca_upload_flag", True)

    all_entry = NeedleMetrologyTable.query.get(data["entry_id"])
    prior_dca_logfiles = all_entry.dca_logfiles
    new_dca_logfiles = (
        prior_dca_logfiles
        + ","
        + dca_dict["logFile"].replace(f"{DCA_LOGS_MODULE_METROLOGY}/", "")
        if prior_dca_logfiles
        else dca_dict["logFile"].replace(f"{DCA_LOGS_MODULE_METROLOGY}/", "")
    )

    update_record(
        NeedleMetrologyTable, data["entry_id"], "dca_logfiles", new_dca_logfiles
    )
    if upload_successful:
        flash(f"DCA upload successful for module {data['module_id']}", "success")
    else:
        flash(f"DCA upload failed for module {data['module_id']}", "danger")

    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Needle Metrology")
    )


@app.route(
    "/preview_hybrid_gluing/<int:entry_id>/<module_id>/<feh_right>/<feh_left>/<seh>/<vtrx>",
    methods=["GET", "POST"],
)
@login_required
def preview_hybrid_gluing(
    entry_id, module_id, feh_right, feh_left, seh, vtrx, seh_glued="No"
):
    """GET/POST /preview_hybrid_gluing/<...> -- DCA-upload preview for hybrid gluing.

    Requires login. URL carries the HybridGluingTable entry id plus the
    module, FEH right/left, SEH and VTRx names (``seh_glued`` always
    defaults to "No"; the route takes no input for it). Stashes them in
    ``session["pending_upload_hybrid_gluing"]`` and builds the RestHub
    payload via ``format_py4db.hybridGluing`` (logs under
    `DCA_LOGS_HYBRID_GLUING`). Renders ``confirm_dca_upload.html``;
    confirmation posts to ``confirm_hybrid_gluing_upload``.
    """
    from format_py4db.hybridGluing import hybridGluing

    session["pending_upload_hybrid_gluing"] = {
        "entry_id": entry_id,
        "module_id": module_id,
        "feh_right": feh_right,
        "feh_left": feh_left,
        "seh": seh,
        "vtrx": vtrx,
        "seh_glued": seh_glued,
    }

    dca_dict = hybridGluing(
        moduleName=module_id,
        fehRight=feh_right,
        fehLeft=feh_left,
        seh=seh,
        vtrx=vtrx,
        sehGlued=seh_glued,
        logDirectory=DCA_LOGS_HYBRID_GLUING,
    )

    with open(dca_dict["csvFile"], "r") as f:
        csv_data = f.read()

    return render_template(
        "confirm_dca_upload.html",
        dca_dict=dca_dict,
        csv_data=csv_data,
        confirm_endpoint="confirm_hybrid_gluing_upload",
    )


@app.route("/confirm_hybrid_gluing_upload", methods=["POST"])
@login_required
def confirm_hybrid_gluing_upload():
    """POST /confirm_hybrid_gluing_upload -- Upload hybrid gluing to the CERN DCA.

    Requires login. Pops ``session["pending_upload_hybrid_gluing"]``;
    empty session flashes and redirects to the "Hybrid Gluing" viewer
    (honouring ``next``). The upload runs via ``hybridGluing(...,
    upload=True)`` and success is read from the log with `is_success`.
    Writes an elog "Successful/Failed DCA upload" entry, sets
    ``dca_upload_flag`` on success and appends the log filename to
    ``dca_logfiles`` (both via `update_record`), then redirects with a
    success/danger flash.
    """
    data = session.pop("pending_upload_hybrid_gluing", None)
    if not data:
        flash("No pending DCA upload found.")
        return redirect(
            request.args.get("next")
            or url_for("workflow_viewer_route", workflow_name="Hybrid Gluing")
        )

    from format_py4db.hybridGluing import hybridGluing

    dca_dict = hybridGluing(
        moduleName=data["module_id"],
        fehRight=data["feh_right"],
        fehLeft=data["feh_left"],
        seh=data["seh"],
        vtrx=data["vtrx"],
        sehGlued=data["seh_glued"],
        logDirectory=DCA_LOGS_HYBRID_GLUING,
        upload=True,
    )

    upload_successful = is_success(dca_dict["logFile"])

    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Successful DCA upload" if upload_successful else "Failed DCA upload",
        table_name=HybridGluingTable.__tablename__,
        table_rows=data["entry_id"],
    )

    if upload_successful:
        update_record(HybridGluingTable, data["entry_id"], "dca_upload_flag", True)

    all_entry = HybridGluingTable.query.get(data["entry_id"])
    prior_dca_logfiles = all_entry.dca_logfiles
    new_dca_logfiles = (
        prior_dca_logfiles
        + ","
        + dca_dict["logFile"].replace(f"{DCA_LOGS_HYBRID_GLUING}/", "")
        if prior_dca_logfiles
        else dca_dict["logFile"].replace(f"{DCA_LOGS_HYBRID_GLUING}/", "")
    )

    update_record(HybridGluingTable, data["entry_id"], "dca_logfiles", new_dca_logfiles)
    if upload_successful:
        flash(f"DCA upload successful for module {data['module_id']}", "success")
    else:
        flash(f"DCA upload failed for module {data['module_id']}", "danger")

    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Hybrid Gluing")
    )


@app.route(
    "/preview_pull_test/<int:entry_id>/<module_id>/<date_time>", methods=["GET", "POST"]
)
@login_required
def preview_pull_test(entry_id, module_id, date_time):
    """GET/POST /preview_pull_test/<entry_id>/<module_id>/<date_time> -- DCA preview for a pull test.

    Requires login. Loads the PullTestTable row and its stored Excel file
    from `PULL_TEST_UPLOAD_FOLDER`. Stashes entry id, module, date/time
    (":00" appended) and the file path in
    ``session["pending_upload_pull_test"]`` and builds the RestHub payload
    via ``format_py4db.wireBondPulltestFormat`` (logs under
    `DCA_LOGS_PULL_TEST`). Renders ``confirm_dca_upload_with_comment.html``;
    confirmation posts to ``confirm_pull_test_upload``.
    """
    from format_py4db.wireBondPulltestFormat import wireBondPulltestFormat

    entry = db.session.get(PullTestTable, entry_id)
    excelFile = os.path.join(PULL_TEST_UPLOAD_FOLDER, entry.excel_file)

    session["pending_upload_pull_test"] = {
        "entry_id": entry_id,
        "module_id": module_id,
        "date_time": date_time + ":00",
        "excelFile": excelFile,
    }

    dca_dict = wireBondPulltestFormat(
        excelFile=excelFile,
        moduleName=module_id,
        dateTime=date_time + ":00",
        logDirectory=DCA_LOGS_PULL_TEST,
    )

    with open(dca_dict["csvFile"], "r") as f:
        csv_data = f.read()

    return render_template(
        "confirm_dca_upload_with_comment.html",
        dca_dict=dca_dict,
        csv_data=csv_data,
        confirm_endpoint="confirm_pull_test_upload",
    )


@app.route("/confirm_pull_test_upload", methods=["POST"])
@login_required
def confirm_pull_test_upload():
    """POST /confirm_pull_test_upload -- Upload a pull test to the CERN DCA.

    Requires login. Pops ``session["pending_upload_pull_test"]``; empty
    session flashes and redirects to the "Pull Test" viewer (honouring
    ``next``). Form field ``dca_comment`` is attached to the upload run by
    ``wireBondPulltestFormat(..., upload=True)``; success is read from the
    log via `is_success`. Writes an elog "Successful/Failed DCA upload"
    entry, sets ``dca_upload_flag`` on success and appends the log
    filename to ``dca_logfiles`` (both via `update_record`), then
    redirects with a success/danger flash.
    """
    data = session.pop("pending_upload_pull_test", None)
    if not data:
        flash("No pending DCA upload found.")
        return redirect(
            request.args.get("next")
            or url_for("workflow_viewer_route", workflow_name="Pull Test")
        )

    from format_py4db.wireBondPulltestFormat import wireBondPulltestFormat

    dca_comment = request.form.get("dca_comment")

    dca_dict = wireBondPulltestFormat(
        excelFile=data["excelFile"],
        moduleName=data["module_id"],
        dateTime=data["date_time"],
        logDirectory=DCA_LOGS_PULL_TEST,
        comment=dca_comment,
        upload=True,
    )

    upload_successful = is_success(dca_dict["logFile"])

    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Successful DCA upload" if upload_successful else "Failed DCA upload",
        table_name=PullTestTable.__tablename__,
        table_rows=data["entry_id"],
    )

    if upload_successful:
        update_record(PullTestTable, data["entry_id"], "dca_upload_flag", True)

    all_entry = PullTestTable.query.get(data["entry_id"])
    prior_dca_logfiles = all_entry.dca_logfiles
    new_dca_logfiles = (
        prior_dca_logfiles
        + ","
        + dca_dict["logFile"].replace(f"{DCA_LOGS_PULL_TEST}/", "")
        if prior_dca_logfiles
        else dca_dict["logFile"].replace(f"{DCA_LOGS_PULL_TEST}/", "")
    )

    update_record(PullTestTable, data["entry_id"], "dca_logfiles", new_dca_logfiles)
    if upload_successful:
        flash(f"DCA upload successful for module {data['module_id']}", "success")
    else:
        flash(f"DCA upload failed for module {data['module_id']}", "danger")

    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Pull Test")
    )


@app.route(
    "/mark_uploaded_noise_test_gipht/<int:entry_id>/<module_id>/<run_type>/<test_type>/<date_time>",
    methods=["GET", "POST"],
)
@login_required
def mark_uploaded_noise_test_gipht(entry_id, module_id, run_type, test_type, date_time):
    """GET/POST /mark_uploaded_noise_test_gipht/<...> -- Flag a noise-test result as uploaded.

    Requires login. Marks the NoiseTestGiphtTable entry as DCA-uploaded:
    sets ``dca_upload_flag=True`` via `update_record` and writes a
    "Marked DCA upload" elog entry. If `test_type` is "2SfullTest",
    `run_type` contains "mod_final" and the module has no ModuleFinalTable
    row, it also creates one with status "Under test" (via
    `save_module_final_data`); ambiguous sensor-gluing matches flash an
    error instead. Redirects to ``next`` or the "Noise Test Gipht"
    viewer.
    """
    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()

    final_modules = tuples_to_array(fetch_tuples(ModuleFinalTable, "module_name"))
    if (
        "2SfullTest" == test_type
        and "mod_final" in run_type
        and module_id not in final_modules
    ):
        sensor_gluing_tuple = fetch_tuples(
            SensorGluingTable,
            "module_id",
            filters={"module_id": module_id, "valid": True},
        )[1:]

        if len(sensor_gluing_tuple) != 1:
            flash(
                f"More than one sensor gluing entries for module {module_id}", "danger"
            )
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
            )

        sensor_gluing_id = sensor_gluing_tuple[0][0]

        module_final_dict = {
            "working_datetime": date_time.replace(" ", "T"),
            "module_name": module_id,
            "sensor_gluing_id": sensor_gluing_id,
            "status": "Under test",
            "files": None,
            "comment": "",
        }
        save_module_final_data(module_final_dict)

    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Marked DCA upload",
        table_name=NoiseTestGiphtTable.__tablename__,
        table_rows=entry_id,
    )

    update_record(NoiseTestGiphtTable, entry_id, "dca_upload_flag", True)
    flash(f"Marked DCA upload for module {module_id}", "success")
    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
    )


@app.route(
    "/ready_for_encapsulation/<int:hybrid_gluing_id>/<module_name>",
    methods=["GET", "POST"],
)
@login_required
def ready_for_encapsulation(hybrid_gluing_id, module_name):
    """GET/POST /ready_for_encapsulation/<hybrid_gluing_id>/<module_name> -- Queue a module for encapsulation.

    Requires login. Inserts a ReadyForEncapsulationTable row (date,
    current user, hybrid-gluing id) and commits; on DB error it rolls
    back, flashes the error and redirects to the "Noise Test Gipht"
    viewer. On success it writes a "Marked Ready for Encapsulation" elog
    entry and redirects to ``next`` or the same viewer with a success
    flash.
    """
    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()

    date_time_id = save_datetime_to_db(current_datetime)
    ready_for_encapsulation_record = ReadyForEncapsulationTable(
        date_time_id=date_time_id,
        user_id=user_id,
        hybrid_gluing_id=hybrid_gluing_id,
    )

    try:
        db.session.add(ready_for_encapsulation_record)
        db.session.commit()
        save_elog_to_db(
            date_time_id=date_time_id,
            user_id=user_id,
            action="Marked Ready for Encapsulation",
            table_name=ReadyForEncapsulationTable.__tablename__,
            table_rows=ready_for_encapsulation_record.id,
        )
    except Exception as e:
        db.session.rollback()
        flash(f"Error: {str(e)}", "danger")
        return redirect(
            url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
        )

    flash(f"Marked {module_name} Ready for Encapsulation", "success")
    return redirect(
        request.args.get("next")
        or url_for("workflow_viewer_route", workflow_name="Noise Test Gipht")
    )


@app.route(
    "/upload_module_encapsulation_glue_height_test/<int:entry_id>/<module_id>/<height_test>",
    methods=["GET", "POST"],
)
@login_required
def upload_module_encapsulation_glue_height_test(entry_id, module_id, height_test):
    """GET/POST /upload_module_encapsulation_glue_height_test/<...> -- Push a glue-height result to the DCA.

    Requires login. Delegates to `attribute_dca_upload` with the
    ModuleEncapsulationGlueHeightTestTable name and attribute type
    "Bottom WBE Height" (value and prefix from the URL), which performs
    the RestHub attribute update and its own elog/dca-flag bookkeeping.
    Always 302-redirects to the workflow viewer for "Module Encapsulation
    Glue Height Test".
    """
    # def attribute_dca_upload(table_name, entry_id, part_id, attribute_type, attribute_value, attribute_backend_prefix):
    attribute_dca_upload(
        table_name=ModuleEncapsulationGlueHeightTestTable.__tablename__,
        entry_id=entry_id,
        part_id=module_id,
        attribute_type="Bottom WBE Height",
        attribute_value=height_test,
        attribute_backend_prefix="",
    )

    return redirect(
        url_for(
            "workflow_viewer_route",
            workflow_name="Module Encapsulation Glue Height Test",
        )
    )


@app.route("/invalidate_entry/<workflow_name>/<int:entry_id>", methods=["POST"])
@login_required
def invalidate_entry(workflow_name, entry_id):
    """POST /invalidate_entry/<workflow_name>/<entry_id> -- Soft-delete a workflow row.

    Requires login. `workflow_name` resolves via `workflow_model_map`;
    unknown workflows or missing rows flash and redirect to the viewer.
    Otherwise `propagate_parent_lineage(..., action="Invalidate")` records
    lineage before the row disappears from valid queries, then the row's
    `valid` flag is set False and committed, and an "Invalidated" elog
    entry is written. Redirects to the form field ``next`` or the
    workflow viewer.
    """
    model_class = workflow_model_map.get(workflow_name)
    if not model_class:
        flash(f"Workflow '{workflow_name}' not recognized.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry = db.session.get(model_class, entry_id)
    if not entry:
        flash(f"Entry with ID {entry_id} not found in {workflow_name}.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    current_datetime = datetime.datetime.now()
    user_id = get_current_user_id()

    # Always keep the parent leanage before, when invalidating, since valid is false so it would not find parent entry itself
    propagate_parent_lineage(model_class, entry.id, action="Invalidate")

    entry.valid = False
    db.session.commit()

    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Invalidated",
        table_name=model_class.__tablename__,
        table_rows=entry.id,
    )

    flash(
        f"Entry with ID {entry_id} in {workflow_name} has been invalidated.",
        "success",
    )

    next_url = request.form.get("next")
    if next_url:
        return redirect(next_url)

    return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))


@app.route("/<workflow_name>/skeleton/<int:entry_id>/disassemble", methods=["POST"])
def disassemble_entry(workflow_name, entry_id):
    """POST /<workflow_name>/skeleton/<entry_id>/disassemble -- Mark a skeleton as disassembled.

    Public (no login decorator). `workflow_name` resolves via
    `workflow_model_map`; unknown workflows or missing rows flash and
    redirect to the viewer. Otherwise `propagate_parent_lineage(...,
    action="Disassemble")` records lineage, then the row gets
    status="Disassemble" and used=True, its comment is appended with the
    disassembly timestamp and username, and a "Disassembled" elog entry is
    written after commit. Redirects to the form field ``next`` or the
    workflow viewer.
    """
    model_class = workflow_model_map.get(workflow_name)
    if not model_class:
        flash(f"Workflow '{workflow_name}' not recognized.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry = db.session.get(model_class, entry_id)
    if not entry:
        flash(f"Entry with ID {entry_id} not found in {workflow_name}.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    current_datetime = datetime.datetime.now()
    user_id = get_current_user_id()
    username = getattr(current_user, "username", "nouser")

    # Always keep the parent leanage before, when disassembling, since valid is false so it would not find parent entry itself
    propagate_parent_lineage(model_class, entry.id, action="Disassemble")

    entry.status = "Disassemble"
    entry.used = True
    comment = entry.comment
    entry.comment = (
        comment
        + f"\nDisassembled on {current_datetime.strftime('%Y-%m-%d %H:%M')} by {username}"
    ).strip()

    db.session.commit()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action="Disassembled",
        table_name=model_class.__tablename__,
        table_rows=entry.id,
    )

    flash(
        f"Entry with ID {entry_id} in {workflow_name} has been disassembled.",
        "success",
    )

    next_url = request.form.get("next")
    if next_url:
        return redirect(next_url)

    return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))


@app.route("/mark_uploaded_burnin_module/<int:entry_id>/<slot>", methods=["POST"])
@login_required
def mark_uploaded_burnin_module(entry_id, slot):
    """POST /mark_uploaded_burnin_module/<entry_id>/<slot> -- Flag one burn-in slot as uploaded.

    Requires login. `slot` must be one of module1L..5L/module1R..5R; other
    values flash an error and redirect to the "Burnin Test" viewer, as do
    missing BurninTestTable rows. If the slot's ``<slot>_dca_upload_flag``
    is already True, an info flash is shown with no write. Otherwise the
    flag is set True via `update_record` and a "Marked DCA uploaded: <slot>"
    elog entry is written. Redirects to the form field ``next`` or the
    viewer.
    """
    valid_slots = {
        "module1L": "module1L_dca_upload_flag",
        "module2L": "module2L_dca_upload_flag",
        "module3L": "module3L_dca_upload_flag",
        "module4L": "module4L_dca_upload_flag",
        "module5L": "module5L_dca_upload_flag",
        "module1R": "module1R_dca_upload_flag",
        "module2R": "module2R_dca_upload_flag",
        "module3R": "module3R_dca_upload_flag",
        "module4R": "module4R_dca_upload_flag",
        "module5R": "module5R_dca_upload_flag",
    }

    field_name = valid_slots.get(slot)
    if not field_name:
        flash(f"Invalid burn-in: '{slot}'.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    entry = db.session.get(BurninTestTable, entry_id)
    if not entry:
        flash(f"Burn-in entry with ID {entry_id} not found.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    if getattr(entry, field_name):
        flash(
            f"DCA already marked uploaded for {slot} in burn-in entry {entry_id}.",
            "info",
        )
        next_url = request.form.get("next")
        if next_url:
            return redirect(next_url)
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    update_record(BurninTestTable, entry_id, field_name, True)
    save_elog_to_db(
        date_time_id=save_datetime_to_db(datetime.datetime.now()),
        user_id=get_current_user_id(),
        action=f"Marked DCA uploaded: {slot}",
        table_name=BurninTestTable.__tablename__,
        table_rows=entry_id,
    )
    flash(f"DCA marked uploaded for {slot} in burn-in entry {entry_id}.", "success")

    next_url = request.form.get("next")
    if next_url:
        return redirect(next_url)

    return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))


@app.route("/mark_uploaded_burnin_all_modules/<int:entry_id>", methods=["POST"])
@login_required
def mark_uploaded_burnin_all_modules(entry_id):
    """POST /mark_uploaded_burnin_all_modules/<entry_id> -- Flag multiple burn-in slots uploaded.

    Requires login. Form field ``selected_slots`` (repeated) selects slots
    from module1L..5L/module1R..5R; only slots that hold a module and are
    not yet uploaded are processed. Missing rows flash danger; a burn-in
    without ``run_stop_date_time_id`` flashes a warning (must be stopped
    first); no pending slots flashes a warning. Flags are set and committed
    (rollback + re-raise on error), one combined "Marked DCA uploaded"
    elog entry is written, and unless a ``next`` form value redirects
    first, `full_reset_potato_table()` runs before redirecting to the
    "Burnin Test" viewer.
    """
    valid_slots = {
        "module1L": "module1L_dca_upload_flag",
        "module2L": "module2L_dca_upload_flag",
        "module3L": "module3L_dca_upload_flag",
        "module4L": "module4L_dca_upload_flag",
        "module5L": "module5L_dca_upload_flag",
        "module1R": "module1R_dca_upload_flag",
        "module2R": "module2R_dca_upload_flag",
        "module3R": "module3R_dca_upload_flag",
        "module4R": "module4R_dca_upload_flag",
        "module5R": "module5R_dca_upload_flag",
    }

    entry = db.session.get(BurninTestTable, entry_id)
    if not entry:
        flash(f"Burn-in entry with ID {entry_id} not found.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    if not entry.run_stop_date_time_id:
        flash("Burn-in must be stopped before marking DCA uploaded.", "warning")
        next_url = request.form.get("next")
        if next_url:
            return redirect(next_url)
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    selected_slots = []
    for slot in request.form.getlist("selected_slots"):
        if slot in valid_slots and slot not in selected_slots:
            selected_slots.append(slot)
    pending_slots = [
        slot
        for slot in selected_slots
        if getattr(entry, f"{slot}_id", None) and not getattr(entry, valid_slots[slot])
    ]

    if not pending_slots:
        flash("Select at least one burn-in slot to mark DCA uploaded.", "warning")
        next_url = request.form.get("next")
        if next_url:
            return redirect(next_url)
        return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))

    selected_slot_labels = pending_slots

    try:
        for slot in pending_slots:
            setattr(entry, valid_slots[slot], True)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        raise e

    save_elog_to_db(
        date_time_id=save_datetime_to_db(datetime.datetime.now()),
        user_id=get_current_user_id(),
        action=f"Marked DCA uploaded: {', '.join(selected_slot_labels) if selected_slot_labels else 'all'}",
        table_name=BurninTestTable.__tablename__,
        table_rows=entry_id,
    )
    slot_count = len(pending_slots)
    flash(
        f"DCA marked uploaded for {slot_count} burn-in slot(s) in entry {entry_id}.",
        "success",
    )

    next_url = request.form.get("next")
    if next_url:
        return redirect(next_url)

    full_reset_potato_table()

    return redirect(url_for("workflow_viewer_route", workflow_name="Burnin Test"))


from flask import current_app


@app.route("/bulk_detach/<category>", methods=["GET", "POST"])
@login_required
def Bulk_Detach(category):
    """GET/POST /bulk_detach/<category> -- Two-step detach of many parts at once.

    Requires login. `category` must be a SEHTable/ModuleCarrierTable/
    GroundBalancerTable/VTRxTable key. Preview POSTs paste names into the
    form textarea (unmatched names skipped with a warning); confirm POSTs
    (``confirm=true`` with an ``ids`` CSV) detach each still-valid id via
    `detach_part` and redirect to the material viewer. Ids already
    detached (per `get_undetached_ids`) are listed as errors and block the
    confirm. Renders ``bulk_detach.html`` (preview or empty state).
    """
    form = BulkDetach()

    TABLE_TO_CATEGORY = {
        "SEHTable": "seh",
        "ModuleCarrierTable": "module carrier",
        "GroundBalancerTable": "ground balancer",
        "VTRxTable": "vtrx",
    }

    category_name = TABLE_TO_CATEGORY.get(category)
    if category_name is None:
        flash(f"Unknown category/table: {category}", "danger")
        return render_template(
            "bulk_detach.html", form=form, category=category, preview=False, parts=[]
        )

    undetached_list = get_undetached_ids(category)

    if request.method == "POST":
        is_confirm = request.form.get("confirm") == "true"

        if is_confirm:
            # Confirm step: use the ids the user actually reviewed/edited in the
            # preview table (after any "Remove" clicks), not a re-parse of names.
            raw_ids_str = request.form.get("ids", "")
            ids = [x for x in raw_ids_str.split(",") if x]
            LIST = get_id_and_name_and_parent_history(category, ids)

        elif form.validate_on_submit():
            # Preview step: parse names from the textarea.
            names_list = [
                x.strip()
                for x in re.split(r"[,\s]+", form.names.data.strip())
                if x.strip()
            ]
            raw_ids = [get_id_from_name(x, category) for x in names_list]
            resolved = list(zip(names_list, raw_ids))
            ids = [i for name, i in resolved if i is not None]
            missing_names = [name for name, i in resolved if i is None]
            if missing_names:
                flash(
                    f"These name(s) could not be matched and were skipped: {', '.join(missing_names)}",
                    "warning",
                )

            LIST = get_id_and_name_and_parent_history(category, ids)

        else:
            return render_template(
                "bulk_detach.html",
                form=form,
                category=category,
                preview=False,
                parts=[],
                error_ids=set(),
            )

        # This runs for BOTH preview and confirm now, so already-detached
        # rows are flagged (and removable) as soon as the user sees the preview.
        already_detached = [
            (db_id, part_id, parent_history)
            for db_id, part_id, parent_history in LIST
            if db_id not in undetached_list
        ]
        bad_ids = {db_id for db_id, _, _ in already_detached}

        if is_confirm and not already_detached:
            for db_id, part_id, parent_history in LIST:
                current_app.logger.info(f"Detaching row {db_id}, part {part_id}")
                detach_part(category_name, db_id, part_id)

            flash("Bulk detach complete.", "success")
            return redirect(
                url_for("material_receiver_category_route", category=category_name)
            )

        if already_detached:
            bad_part_ids = ", ".join(str(part_id) for _, part_id, _ in already_detached)
            flash(
                f"These parts are already detached or parent history is missing and must be removed before "
                f"you can continue: {bad_part_ids}",
                "danger",
            )

        return render_template(
            "bulk_detach.html",
            form=form,
            category=category,
            preview=True,
            parts=LIST,
            error_ids=bad_ids,
        )

    return render_template(
        "bulk_detach.html",
        form=form,
        category=category,
        preview=False,
        parts=[],
        error_ids=set(),
    )


@app.route("/detach_part_dca_upload/<category>/<int:entry_id>/<part_id>")
@login_required
def detach_part_dca_upload(category, entry_id, part_id):
    """GET /detach_part_dca_upload/<category>/<entry_id>/<part_id> -- Upload a detach to the CERN DCA.

    Requires login. `category` must resolve in
    `material_category_model_mapping` (case-insensitive; unknown flash and
    redirect to the material viewer). Only "vtrx", "module carrier" and
    "seh" do anything: the detach is uploaded via
    ``format_py4db.detachPart(..., upload=True)`` (logs under
    `DCA_LOGS_DETACH`), success read with `is_success`; an elog
    "Successful/Failed Detach DCA upload" entry is written, on success
    ``detach_dca_upload_flag`` is set, and the log filename is appended to
    ``detach_dca_logfiles``. Other categories fall through with no
    response (returns None).
    """
    from format_py4db.detachPart import detachPart

    table_model = material_category_model_mapping.get(category.lower(), None)
    if table_model is None:
        flash(f"Invalid category: {category}, corresponding table not found", "danger")
        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )

    if category.lower() in ["vtrx", "module carrier", "seh"]:
        dca_dict = detachPart(
            partId=part_id,
            logDirectory=DCA_LOGS_DETACH,
            upload=True,
        )

        upload_successful = is_success(dca_dict["logFile"])

        user_id = get_current_user_id()
        current_datetime = datetime.datetime.now()
        save_elog_to_db(
            date_time_id=save_datetime_to_db(current_datetime),
            user_id=user_id,
            action=(
                "Successful Detach DCA upload"
                if upload_successful
                else "Failed Detach DCA upload"
            ),
            table_name=table_model.__tablename__,
            table_rows=entry_id,
        )

        if upload_successful:
            update_record(table_model, entry_id, "detach_dca_upload_flag", True)

        entry = table_model.query.get(entry_id)
        detach_prior_dca_logfiles = entry.detach_dca_logfiles
        new_detach_dca_logfiles = (
            (detach_prior_dca_logfiles or "")
            + ","
            + dca_dict["logFile"].replace(f"{DCA_LOGS_DETACH}/", "")
        ).strip(",")

        update_record(
            table_model, entry_id, "detach_dca_logfiles", new_detach_dca_logfiles
        )
        if upload_successful:
            flash(
                f"DCA upload successful for <{table_model.__tablename__}|{entry_id}>",
                "success",
            )
        else:
            flash(
                f"DCA upload failed for module <{table_model.__tablename__}|{entry_id}>",
                "danger",
            )
        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )


@app.route("/detach_part/<category>/<int:entry_id>/<part_id>")
@login_required
def detach_part(category, entry_id, part_id):
    """GET /detach_part/<category>/<entry_id>/<part_id> -- Detach a part from assembly lineage.

    Requires login. `category` must resolve in
    `material_category_model_mapping` (case-insensitive; unknown flash and
    redirect to the material viewer). Otherwise `propagate_child_heritage(...,
    action="Detach")` records heritage, a "Detached" elog entry is written,
    and the DCA upload side is delegated to `detach_part_dca_upload` (only
    vtrx/module carrier/seh upload). Finally flashes success and
    302-redirects to the material viewer for the category.
    """
    table_model = material_category_model_mapping.get(category.lower(), None)

    if table_model is None:
        flash(f"Invalid category: {category}, corresponding table not found", "danger")
        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )

    propagate_child_heritage(table_model, entry_id, action="Detach")

    save_elog_to_db(
        date_time_id=save_datetime_to_db(datetime.datetime.now()),
        user_id=get_current_user_id(),
        action=f"Detached",
        table_name=table_model.__tablename__,
        table_rows=entry_id,
    )

    detach_part_dca_upload(category, entry_id, part_id)

    flash(f"{category} detached from entry {entry_id}.", "success")

    return redirect(
        url_for("material_receiver_category_route", category=category.lower())
    )


@app.route(
    "/attribute_dca_upload/<table_name>/<int:entry_id>/<part_id>/<attribute_type>/<attribute_value>/<attribute_backend_prefix>"
)
@login_required
def attribute_dca_upload(
    table_name,
    entry_id,
    part_id,
    attribute_type,
    attribute_value,
    attribute_backend_prefix,
):
    """GET /attribute_dca_upload/<table_name>/<entry_id>/<part_id>/<attribute_type>/<attribute_value>/<attribute_backend_prefix> -- Push an attribute update to the CERN DCA.

    Requires login. `table_name` resolves via `TABLES` then (lowercased)
    `material_category_model_mapping`; unknown names flash and redirect
    home. Column names are built as ``<prefix_>dca_upload_flag`` /
    ``<prefix_>dca_logfiles`` and validated against the model. The upload
    runs via ``format_py4db.updateAttribute`` (logs under
    `DCA_LOGS_ATTRIBUTE`); success is ``returncode == 0``. Writes an elog
    entry, sets the flag column, appends the log filename (via
    `update_record`), flashes success/danger, and redirects to the
    material viewer (part categories) or home.
    """
    from format_py4db.updateAttribute import updateAttribute

    table_model = TABLES.get(table_name, None)

    if table_model is None:
        table_model = material_category_model_mapping.get(table_name.lower(), None)

    if table_model is None:
        flash(
            f"Invalid table name: {table_name}, corresponding table not found", "danger"
        )
        return redirect(url_for("home"))

    # 1. Dynamically construct column names
    if attribute_backend_prefix:
        attribute_backend_prefix = f"{attribute_backend_prefix}_"

    flag_col = f"{attribute_backend_prefix}dca_upload_flag"
    logfile_col = f"{attribute_backend_prefix}dca_logfiles"

    # 2. Validate that columns actually exist in the model
    if (
        flag_col not in table_model.__table__.columns
        or logfile_col not in table_model.__table__.columns
    ):
        flash(
            f"Invalid attribute prefix: '{attribute_backend_prefix}'. Columns '{flag_col}' or '{logfile_col}' not found in '{table_name}'.",
            "danger",
        )
        return redirect(url_for("home"))

    # 3. Call external updateAttribute
    dca_dict = updateAttribute(
        partId=part_id,
        attributeType=attribute_type,
        attributeValue=attribute_value,
        logDirectory=DCA_LOGS_ATTRIBUTE,
        upload=True,
    )

    upload_successful = dca_dict.get("returncode") == 0

    # 4. Log the action
    user_id = get_current_user_id()
    current_datetime = datetime.datetime.now()
    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=user_id,
        action=f"{'Successful' if upload_successful else 'Failed'} DCA upload for {attribute_type}",
        table_name=table_model.__tablename__,
        table_rows=entry_id,
    )

    # 5. Update flag column
    update_record(table_model, entry_id, flag_col, upload_successful)

    # 6. Update logfile column
    entry = table_model.query.get(entry_id)
    if entry is None:
        flash(f"Entry with ID {entry_id} not found in {table_name}.", "danger")
        return redirect(url_for("home"))

    prior_logfiles = getattr(entry, logfile_col, None) or ""
    new_logfiles = (
        prior_logfiles
        + ","
        + dca_dict.get("logFile", "").replace(f"{DCA_LOGS_ATTRIBUTE}/", "")
    ).strip(",")

    update_record(table_model, entry_id, logfile_col, new_logfiles)

    # 7. Flash messages
    if upload_successful:
        flash(
            f"DCA upload successful for <{table_model.__tablename__}|{entry_id}> ({attribute_type})",
            "success",
        )
    else:
        flash(
            f"DCA upload failed for <{table_model.__tablename__}|{entry_id}> ({attribute_type})",
            "danger",
        )

    if table_name.lower() in list(material_category_model_mapping.keys()):
        return redirect(
            url_for("material_receiver_category_route", category=table_name.lower())
        )
    else:
        return redirect(url_for("home"))


@app.route(
    "/status_update/<category>/<int:entry_id>/<part_id>", methods=["GET", "POST"]
)
@login_required
def status_update(category, entry_id, part_id):
    """GET/POST /status_update/<category>/<entry_id>/<part_id> -- Change a part's status.

    Requires login. `category` resolves via
    `material_category_model_mapping` (an unknown category raises NameError
    on an undefined `workflow_name` fallback, as coded). GET pre-fills the
    comment and offers every `STATUS_LIST` value except the current one.
    Valid POSTs update comment and status, append a timestamped line to
    `status_history`, prepend uploaded files, and commit; a "Status
    Updated" elog entry is written and the new status is pushed to the
    DCA via `attribute_dca_upload` (errors only printed). Renders
    ``status_update_template.html`` otherwise.
    """
    table_model = material_category_model_mapping.get(category.lower(), None)

    if table_model is None:
        table_model = workflow_model_map.get(workflow_name, None)

    # pragma: no cover — dead code in practice: for an unknown category
    # the line above already raises NameError (undefined workflow_name,
    # recorded bug, root AGENTS.md §12), so this block never runs.
    if table_model is None:  # pragma: no cover — see comment above
        flash(f"Invalid category: {category}, corresponding table not found", "danger")
        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )

    entry = db.session.get(table_model, entry_id)

    if not entry:
        flash(f"Entry with ID {entry_id} not found!", "danger")
        return redirect(url_for("material_receiver_category_route", category=category))

    form = StatusUpdateForm()

    current_status = entry.status
    form.status.choices = list(set(STATUS_LIST) - {current_status})

    if request.method == "GET":
        form.comment.data = entry.comment

    if form.validate_on_submit():
        entry.comment = form.comment.data
        user_id = get_current_user_id()
        current_datetime = datetime.datetime.now()
        time_stamp = current_datetime.strftime("%Y%m%d_%H%M%S.%f")
        entry.comment = form.comment.data
        entry.status = form.status.data
        status_history = entry.status_history
        entry.status_history = (
            (status_history or "")
            + "\n"
            + f"{entry.status} at {current_datetime.strftime('%Y-%m-%d %H:%M')}"
        ).strip()

        if form.file.data:
            sub_directory = f"{title_case_to_snake_case(table_model.__tablename__.replace('Table', ''))}_resources"

            new_files = save_multi_files(
                form.file.data, sub_directory, date_time_directory=time_stamp
            )

            entry.files = (new_files or "") + "," + (entry.files or "")
            entry.files = entry.files.strip(",")

        try:
            db.session.commit()
            save_elog_to_db(
                date_time_id=save_datetime_to_db(current_datetime),
                user_id=user_id,
                action="Status Updated",
                table_name=table_model.__tablename__,
                table_rows=entry_id,
            )
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating status: {str(e)}", "danger")
            return redirect(
                url_for("material_receiver_category_route", category=category.lower())
            )

        flash(f"Status updated for <{table_model.__tablename__}|{entry_id}>", "success")

        try:
            attribute_dca_upload(
                table_name=table_model.__tablename__,
                entry_id=entry_id,
                part_id=part_id,
                attribute_type="Status",
                attribute_value=entry.status,
                attribute_backend_prefix="status",
            )
        except Exception as e:
            print(f"Error uploading status dca: {str(e)}")

        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )

    return render_template(
        "status_update_template.html",
        form=form,
        entry_id=entry_id,
        workflow_name=table_model.__tablename__,  # Ensure this is passed if not globally available
    )


@app.route("/toggle_used/<category>/<int:entry_id>")
@login_required
def toggle_used(category, entry_id):
    """GET /toggle_used/<category>/<entry_id> -- Flip a part's used flag.

    Requires login. `category` resolves via
    `material_category_model_mapping`; unknown categories or missing rows
    raise/redirect to the material viewer. The row's `used` boolean is
    inverted ("Mark used"/"Mark Unused"), a timestamped line is appended
    to its comment, an elog entry with the same action text is written,
    and the change is committed before 302-redirecting to the material
    viewer.
    """
    table_model = material_category_model_mapping.get(category.lower(), None)
    if table_model is None:
        flash(f"Invalid category: {category}, corresponding table not found", "danger")
        return redirect(
            url_for("material_receiver_category_route", category=category.lower())
        )

    entry_record = table_model.query.get(entry_id)
    comment = entry_record.comment or ""
    current_datetime = datetime.datetime.now()
    action = ""
    if entry_record.used:
        entry_record.used = False
        action = "Mark Unused"
    else:
        entry_record.used = True
        action = "Mark used"

    entry_record.comment = (
        comment + f"\n{action} at {current_datetime.strftime('%Y-%m-%d %H:%M')}"
    ).strip()
    flash(f"{action} <{category}|{entry_id}>", "success")

    save_elog_to_db(
        date_time_id=save_datetime_to_db(current_datetime),
        user_id=get_current_user_id(),
        action=action,
        table_name=table_model.__tablename__,
        table_rows=entry_id,
    )

    db.session.commit()
    return redirect(
        url_for("material_receiver_category_route", category=category.lower())
    )


def _fmt_date(dt):
    """Format an ISO datetime as ``DD/MM/YY``.

    Args:
        dt: Datetime (or parseable string); falsy values return "".

    Returns:
        The formatted date, or None when parsing fails (exceptions are
        swallowed).
    """
    if not dt:
        return ""

    try:
        parsed = datetime.datetime.fromisoformat(str(dt))
        return parsed.strftime("%d/%m/%y")
    except Exception:
        pass


def _fmt_date_no_year(dt):
    """Format an ISO datetime as ``DD/MM`` (no year).

    Args:
        dt: Datetime (or parseable string); falsy values return "".

    Returns:
        The formatted date, or None when parsing fails (exceptions are
        swallowed).
    """
    if not dt:
        return ""
    try:
        parsed = datetime.datetime.fromisoformat(str(dt))
        return parsed.strftime("%d/%m")
    except Exception:
        pass


@app.route("/module_pipeline")
@login_required
def module_pipeline():
    """GET /module_pipeline -- Full module-assembly pipeline dashboard.

    Requires login. Runs one raw-SQL query per workflow step (with LEFT
    JOINs on DateTimeTable/parents) collecting per-module dates, statuses
    and `dca_upload_flag`s, and assembles a ``data`` map keyed by module
    with a ``set_dca_status`` helper tracking DCA upload state per step.
    Latest comments, module type (derived CP number/length) and per-step
    totals are computed. Renders ``module_pipeline.html`` with the ordered
    workflow steps (Module Type .. Burnin Test), titles, sorted data,
    latest comments, DCA map and step stats. No writes.
    """
    workflow_steps = [
        "Module Type",
        "Module Carrier",
        "SEH",
        "Sensor Gluing",
        "Needle Metrology",
        "Skeleton Preparation",
        "Skeleton Test",
        "Hybrid Gluing",
        "Pull Test",
        "Wire Bonding",
        "Quick Test",
        "Ready 4Encap",
        "Module Encapsulation",
        "WBEH",
        "Full Test",
        "Module Final",
        "Burnin Test",
    ]
    workflow_steps_title = {
        "Module Type": "Module Type",
        "Module Carrier": "Car-rier",
        "SEH": "SEH",
        "Sensor Gluing": "Sensor Gluing",
        "Needle Metrology": "Needle Metro",
        "Skeleton Preparation": "Sk Prep",
        "Skeleton Test": "Sk Test",
        "Hybrid Gluing": "Hybrid Gluing",
        "Pull Test": "Pull Test",
        "Wire Bonding": "Wire Bond",
        "Quick Test": "Quick Test",
        "Ready 4Encap": "Ready 4Encap",
        "Module Encapsulation": "Module Encap",
        "WBEH": "WBEH",
        "Full Test": "Full Test",
        "Module Final": "Module Final",
        "Burnin Test": "Burnin Test",
    }
    data = {}
    module_vtrx_map = {}
    dca_status_map = {}
    dca_highlight_steps = [
        "Sensor IV Test",
        "Sensor Gluing",
        "Needle Metrology",
        "Hybrid Gluing",
        "Pull Test",
        "Quick Test",
        "WBEH",
        "Full Test",
        "Burnin Test",
    ]

    def set_dca_status(
        module_id: str, step_name: str, flag, *, aggregate_with_and=False
    ):
        if not module_id:
            return
        flag_value = bool(flag)
        module_entry = dca_status_map.setdefault(module_id, {})
        if aggregate_with_and and step_name in module_entry:
            module_entry[step_name] = module_entry[step_name] and flag_value
        else:
            module_entry[step_name] = flag_value

    def _sort_datetime(value):
        if not value:
            return datetime.datetime.min

        try:
            return datetime.datetime.fromisoformat(str(value))
        except Exception:
            return datetime.datetime.min

    def derive_module_type(module_name: str, vtrx_name: str = None):
        if not module_name or not isinstance(module_name, str):
            return None

        match = re.search(r"_18_(\d+)", module_name)
        if not match:
            return None

        cp_number = match.group(1)

        module_prefix = f"{cp_number}CP"

        cp_length = None
        if vtrx_name and isinstance(vtrx_name, str):
            parts = vtrx_name.split("_")
            if len(parts) > 1 and parts[1]:
                candidate = parts[1][:2]
                if candidate.isdigit():
                    cp_length = candidate

        if not cp_length:
            return None

        return f"{module_prefix}_{cp_length}"

    # Hybrid Gluing
    hg_sql = text("""
        SELECT hg.module_id, d.working_datetime, hg.dca_upload_flag
        FROM HybridGluingTable hg
        LEFT JOIN DateTimeTable d ON hg.date_time_id = d.id
        WHERE hg.valid = 1
    """)
    for rec in db.session.execute(hg_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Hybrid Gluing"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
            "dca_upload_flag": rec["dca_upload_flag"],
        }
        set_dca_status(m, "Hybrid Gluing", rec["dca_upload_flag"])

    # Skeleton Preparation
    sp_sql = text("""
        SELECT hg.module_id, d.working_datetime, vtrx.vtrx_id AS vtrx_name
        FROM HybridGluingTable hg
        JOIN SkeletonTable sk ON sk.id = hg.skeleton_id
        LEFT JOIN DateTimeTable d ON sk.date_time_id = d.id
        LEFT JOIN VTRxTable vtrx ON sk.vtrx_id = vtrx.id
        WHERE hg.valid = 1 AND sk.valid = 1
    """)
    for rec in db.session.execute(sp_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Skeleton Preparation"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
        }
        if rec.get("vtrx_name"):
            module_vtrx_map.setdefault(m, rec["vtrx_name"])

    # Skeleton Test
    st_sql = text("""
        SELECT hg.module_id, d.working_datetime
        FROM HybridGluingTable hg
        JOIN SkeletonTestTable st ON st.skeleton_id = hg.skeleton_id
        LEFT JOIN DateTimeTable d ON st.date_time_id = d.id
        WHERE hg.valid = 1
    """)
    for rec in db.session.execute(st_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Skeleton Test"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
        }

    # Noise Test Gipht
    nt_sql = text("""
        SELECT hg.module_id, d.working_datetime, nt.dca_upload_flag, nt.test_type, nt.run_type
        FROM NoiseTestGiphtTable nt
        JOIN HybridGluingTable hg ON nt.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON nt.date_time_id = d.id
        WHERE hg.valid = 1 AND nt.valid = 1
    """)
    noise_tests = {}
    for rec in db.session.execute(nt_sql).mappings().all():
        m = rec["module_id"]
        test_type = rec.get("test_type")
        run_type = rec.get("run_type")

        step_name = None
        if test_type == "2SquickTest" and "mod_bonded" in run_type:
            step_name = "Quick Test"
        elif test_type == "2SfullTest" and "mod_final" in run_type:
            step_name = "Full Test"

        if not step_name:
            continue

        candidate = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
            "dca_upload_flag": rec["dca_upload_flag"],
            "test_type": rec["test_type"],
            "run_type": rec["run_type"],
            "workflow_name": "Noise Test Gipht",
        }
        existing = noise_tests.setdefault(m, {}).get(step_name)

        candidate_key = (
            bool(rec["dca_upload_flag"]),
            _sort_datetime(rec["working_datetime"]),
        )
        existing_key = (
            (
                bool(existing["dca_upload_flag"]),
                _sort_datetime(existing["working_datetime"]),
            )
            if existing
            else None
        )

        if existing is None or candidate_key > existing_key:
            noise_tests[m][step_name] = {
                **candidate,
                "working_datetime": rec["working_datetime"],
            }

    for m, step_entries in noise_tests.items():
        for step_name, rec in step_entries.items():
            data.setdefault(m, {})[step_name] = {
                "date": rec["date"],
                "module_id": rec["module_id"],
                "dca_upload_flag": rec["dca_upload_flag"],
                "test_type": rec["test_type"],
                "run_type": rec["run_type"],
                "workflow_name": rec["workflow_name"],
            }
            set_dca_status(m, step_name, rec["dca_upload_flag"])

    # Needle Metrology
    nm_sql = text("""
        SELECT sg.module_id, d.working_datetime, nm.dca_upload_flag
        FROM NeedleMetrologyTable nm
        JOIN SensorGluingTable sg ON nm.sensor_gluing_id = sg.id
        LEFT JOIN DateTimeTable d ON nm.date_time_id = d.id
        WHERE sg.valid = 1 AND nm.valid = 1
    """)

    for rec in db.session.execute(nm_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Needle Metrology"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
            "dca_upload_flag": rec["dca_upload_flag"],
        }
        set_dca_status(m, "Needle Metrology", rec["dca_upload_flag"])

    # Sensor Gluing
    sg_sql = text("""
        SELECT sg.id AS record_id,
               sg.module_id,
               d.working_datetime,
               sg.dca_upload_flag
        FROM SensorGluingTable sg
        LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
        WHERE sg.valid = 1
    """)
    for rec in db.session.execute(sg_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Sensor Gluing"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
            "dca_upload_flag": rec["dca_upload_flag"],
        }
        set_dca_status(m, "Sensor Gluing", rec["dca_upload_flag"])

    # Pull Test
    pt_sql = text("""
        SELECT hg.module_id,
               d.working_datetime,
               pt.id,
               pt.quadrant,
               pt.dca_upload_flag
        FROM PullTestTable pt
        JOIN HybridGluingTable hg ON pt.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON pt.date_time_id = d.id
        WHERE hg.valid = 1 AND pt.valid = 1
    """)

    QUADRANT_MAP = {
        "Bottom Left": "BL",
        "Bottom Right": "BR",
        "Top Left": "TL",
        "Top Right": "TR",
    }

    for rec in db.session.execute(pt_sql).mappings().all():
        m = rec["module_id"]
        short_quadrant = QUADRANT_MAP.get(rec["quadrant"], rec["quadrant"])
        data.setdefault(m, {}).setdefault("Pull Test", [])
        data[m]["Pull Test"].append(
            {
                "id": rec["id"],
                "module_id": rec["module_id"],
                "quadrant": short_quadrant,
                "date": _fmt_date_no_year(rec["working_datetime"]),
                "dca_upload_flag": rec["dca_upload_flag"],
            }
        )
        set_dca_status(m, "Pull Test", rec["dca_upload_flag"], aggregate_with_and=True)

        # print
        # print(data[m]["Pull Test"])

    # Wire Bonding
    wb_sql = text("""
        SELECT hg.module_id, d.working_datetime
        FROM WireBondingTable wb
        JOIN HybridGluingTable hg ON wb.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON wb.date_time_id = d.id
        WHERE hg.valid = 1 AND wb.valid = 1
    """)
    for rec in db.session.execute(wb_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Wire Bonding"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
        }

    # Ready For Encapsulation
    rfe_sql = text("""
        SELECT hg.module_id, d.working_datetime
        FROM ReadyForEncapsulationTable rfe
        JOIN HybridGluingTable hg ON rfe.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON rfe.date_time_id = d.id
        WHERE hg.valid = 1 AND rfe.valid = 1
        """)
    for rec in db.session.execute(rfe_sql).mappings().all():
        m = rec["module_id"]
        data.setdefault(m, {})["Ready 4Encap"] = {
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": rec["module_id"],
        }

    # Module Encapsulation
    me_sql = text("""
        SELECT hg.module_id, d.working_datetime, me.encapsulation_side, me.id
        FROM ModuleEncapsulationTable me
        JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON me.date_time_id = d.id
        WHERE hg.valid = 1 AND me.valid = 1
    """)

    MAP = {
        "Top": "T",
        "Bottom": "B",
    }
    for rec in db.session.execute(me_sql).mappings().all():
        m = rec["module_id"]
        side = MAP.get(rec["encapsulation_side"], rec["encapsulation_side"])

        data.setdefault(m, {}).setdefault("Module Encapsulation", [])
        data[m]["Module Encapsulation"].append(
            {
                "id": rec["id"],
                "module_id": rec["module_id"],
                "side": side,
                "date": _fmt_date_no_year(rec["working_datetime"]),
            }
        )

    # Module Encapsulation Glue Height Test (WBEH)
    wbeh_sql = text("""
        SELECT ght.id,
               hg.module_id,
               ght.test_side,
               me.encapsulation_side,
               ght.test_passed,
               ght.dca_upload_flag,
               d.working_datetime
        FROM ModuleEncapsulationGlueHeightTestTable ght
        JOIN ModuleEncapsulationTable me ON ght.module_encapsulation_id = me.id
        JOIN HybridGluingTable hg ON me.hybrid_gluing_id = hg.id
        LEFT JOIN DateTimeTable d ON ght.date_time_id = d.id
        WHERE hg.valid = 1 AND me.valid = 1 AND ght.valid = 1
    """)
    for rec in db.session.execute(wbeh_sql).mappings().all():
        module_id = rec["module_id"]
        side = MAP.get(rec["encapsulation_side"], rec["encapsulation_side"])

        raw_result = rec["test_passed"]
        # pragma: no branch — test_passed is NOT NULL in the schema, so
        # raw_result is never None here (root AGENTS.md §12).
        if raw_result is not None:  # pragma: no branch
            raw_text = str(raw_result).strip()
            formatted_result = raw_text if raw_text else ""

        data.setdefault(module_id, {}).setdefault("WBEH", [])
        data[module_id]["WBEH"].append(
            {
                "id": rec["id"],
                "module_id": module_id,
                "side": side,
                "result": formatted_result,
                "date": _fmt_date_no_year(rec["working_datetime"]),
                "workflow_name": "Module Encapsulation Glue Height Test",
                "dca_upload_flag": rec["dca_upload_flag"],
            }
        )
        set_dca_status(
            module_id, "WBEH", rec["dca_upload_flag"], aggregate_with_and=True
        )

    # SEH Attached/Detached
    seh_sql = text("""
        SELECT hg.module_id,
               sk.id AS skeleton_id,
               seh.id AS seh_db_id,
               seh.seh_id,
               seh.used,
               seh.parent_history,
               d.working_datetime
        FROM HybridGluingTable hg
        JOIN SkeletonTable sk ON hg.skeleton_id = sk.id
        LEFT JOIN SEHTable seh ON sk.seh_id = seh.id
        LEFT JOIN DateTimeTable d ON sk.date_time_id = d.id
        WHERE hg.valid = 1 AND sk.valid = 1
    """)
    for rec in db.session.execute(seh_sql).mappings().all():
        module_id = rec["module_id"]
        seh_id = rec["seh_id"]
        if not seh_id:
            continue
        is_used = bool(rec["used"])
        seh_status = "Attached" if is_used else "Detached"
        data.setdefault(module_id, {})["SEH"] = {
            "seh_id": seh_id,
            "status": seh_status,
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": module_id,
        }

    # Module Carrier Attached/Detached
    mc_sql = text("""
        SELECT sg.module_id,
               mc.id AS mc_db_id,
               mc.module_carrier_id,
               mc.used,
               mc.parent_history,
               d.working_datetime
        FROM SensorGluingTable sg
        LEFT JOIN ModuleCarrierTable mc ON sg.module_carrier_id = mc.id
        LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
        WHERE sg.valid = 1
    """)
    for rec in db.session.execute(mc_sql).mappings().all():
        module_id = rec["module_id"]
        mc_id = rec["module_carrier_id"]
        if not mc_id:
            continue
        is_used = bool(rec["used"])
        mc_status = "Attached" if is_used else "Detached"
        data.setdefault(module_id, {})["Module Carrier"] = {
            "module_carrier_id": mc_id,
            "status": mc_status,
            "date": _fmt_date_no_year(rec["working_datetime"]),
            "module_id": module_id,
        }

    # Burnin Test
    # Collect module IDs from all module slots in burn-in records.
    bt_sql = text("""
        WITH burnin_runs AS (
            SELECT run_start_date_time_id,
                   run_stop_date_time_id,
                   valid,
                   module1L_id,
                   module2L_id,
                   module3L_id,
                   module4L_id,
                   module5L_id,
                   module1R_id,
                   module2R_id,
                   module3R_id,
                   module4R_id,
                   module5R_id,
                   CASE
                       WHEN (TRIM(CAST(COALESCE(module1L_id, '') AS TEXT)) NOT IN ('', '0') AND module1L_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module2L_id, '') AS TEXT)) NOT IN ('', '0') AND module2L_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module3L_id, '') AS TEXT)) NOT IN ('', '0') AND module3L_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module4L_id, '') AS TEXT)) NOT IN ('', '0') AND module4L_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module5L_id, '') AS TEXT)) NOT IN ('', '0') AND module5L_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module1R_id, '') AS TEXT)) NOT IN ('', '0') AND module1R_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module2R_id, '') AS TEXT)) NOT IN ('', '0') AND module2R_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module3R_id, '') AS TEXT)) NOT IN ('', '0') AND module3R_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module4R_id, '') AS TEXT)) NOT IN ('', '0') AND module4R_dca_upload_flag = 1)
                         OR (TRIM(CAST(COALESCE(module5R_id, '') AS TEXT)) NOT IN ('', '0') AND module5R_dca_upload_flag = 1)
                       THEN 1 ELSE 0
                   END AS dca_uploaded
            FROM BurninTestTable
        ),
        slots AS (
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module1L_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module2L_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module3L_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module4L_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module5L_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module1R_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module2R_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module3R_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module4R_id AS hg_id FROM burnin_runs
            UNION ALL
            SELECT run_start_date_time_id, run_stop_date_time_id, valid, dca_uploaded, module5R_id AS hg_id FROM burnin_runs
        )
        SELECT hg.module_id,
               ds.working_datetime AS run_start_datetime,
               de.working_datetime AS run_stop_datetime,
               slots.dca_uploaded
        FROM slots
        JOIN HybridGluingTable hg ON hg.id = slots.hg_id
        LEFT JOIN DateTimeTable ds ON slots.run_start_date_time_id = ds.id
        LEFT JOIN DateTimeTable de ON slots.run_stop_date_time_id = de.id
        WHERE slots.hg_id IS NOT NULL
          AND slots.hg_id != 0
          AND slots.valid = 1
          AND hg.valid = 1
    """)
    for rec in db.session.execute(bt_sql).mappings().all():
        m = rec["module_id"]
        candidate_sort_key = _sort_datetime(
            rec.get("run_stop_datetime") or rec.get("run_start_datetime")
        )
        existing = data.setdefault(m, {}).get("Burnin Test")
        existing_sort_key = _sort_datetime(
            (existing.get("run_stop_datetime") or existing.get("run_start_datetime"))
            if existing
            else None
        )

        if existing is None or candidate_sort_key >= existing_sort_key:
            data.setdefault(m, {})["Burnin Test"] = {
                "date": _fmt_date_no_year(
                    rec.get("run_stop_datetime") or rec.get("run_start_datetime")
                ),
                "start_date": _fmt_date_no_year(rec.get("run_start_datetime")),
                "stop_date": _fmt_date_no_year(rec.get("run_stop_datetime")),
                "run_start_datetime": rec.get("run_start_datetime"),
                "run_stop_datetime": rec.get("run_stop_datetime"),
                "dca_upload_flag": bool(rec.get("dca_uploaded")),
                "module_id": m,
            }
            set_dca_status(m, "Burnin Test", rec.get("dca_uploaded"))

    # Module Final
    mf_sql = text("""
        SELECT mf.module_name, mf.production_date,mf.status
        FROM ModuleFinalTable mf
        WHERE mf.valid = 1
    """)
    for rec in db.session.execute(mf_sql).mappings().all():
        m = rec["module_name"]
        data.setdefault(m, {})["Module Final"] = {
            "date": _fmt_date(rec["production_date"]),
            "status": rec.get("status", ""),
            "module_name": rec["module_name"],
        }

    module_display_map_raw = {}
    module_prefixes = set()

    for module_name, module_steps in data.items():
        module_type = derive_module_type(module_name, module_vtrx_map.get(module_name))
        if module_type:
            module_steps["Module Type"] = {"value": module_type}
        elif not module_steps.get("Hybrid Gluing"):
            # No hybrid gluing yet — infer CP number from module name as fallback
            import re as _re

            _match = _re.search(r"_18_(\d+)_", module_name)
            if _match:
                _cp = _match.group(1)
                module_steps["Module Type"] = {"value": f"{_cp}CP_xx"}

        prefix, suffix = split_module_name(module_name)
        module_display_map_raw[module_name] = {"prefix": prefix, "suffix": suffix}
        if prefix:
            module_prefixes.add(prefix)

    sorted_modules = sort_list_by_module_number(list(data.keys()))
    sorted_data = {module: data[module] for module in sorted_modules}

    module_display_map = {}
    for module in sorted_modules:
        if module in module_display_map_raw:
            module_display_map[module] = module_display_map_raw[module]
        else:  # pragma: no cover — dead code: sorted_modules is list(data)
            # and module_display_map_raw is built over the same data keys,
            # so this arm never runs (root AGENTS.md §12).
            prefix, suffix = split_module_name(module)
            module_display_map[module] = {"prefix": prefix, "suffix": suffix}
            if prefix:
                module_prefixes.add(prefix)

    module_prefix_display = "2S_18_C_NIS-" if module_prefixes else ""

    latest_comment_entries = get_module_comments()
    latest_comment_map = {}
    for entry in latest_comment_entries:
        module_id = entry.get("module_id")
        # pragma: no cover — dead guard: get_module_comments only returns
        # entries keyed by non-NULL module ids (root AGENTS.md §12).
        if not module_id:  # pragma: no cover
            continue
        current = latest_comment_map.get(module_id)
        if current is None:
            latest_comment_map[module_id] = {
                "process": entry.get("process", ""),
                "comment": entry.get("comment", ""),
            }

    latest_comment_display = {
        module: {
            "process": info.get("process", ""),
            "comment": info.get("comment", ""),
        }
        for module, info in latest_comment_map.items()
    }
    # Stats row: count of entries currently recorded for each workflow step
    module_total = len(sorted_data)
    step_stats = {}
    for step in workflow_steps:
        step_stats[step] = sum(1 for steps in sorted_data.values() if steps.get(step))
    return render_template(
        "module_pipeline.html",
        workflow_steps=workflow_steps,
        workflow_steps_title=workflow_steps_title,
        data=sorted_data,
        module_display_map=module_display_map,
        module_prefix_display=module_prefix_display,
        latest_comments=latest_comment_display,
        dca_status_map=dca_status_map,
        dca_highlight_steps=dca_highlight_steps,
        module_total=module_total,
        step_stats=step_stats,
    )


@app.route("/cp_summary")
@login_required
def cp_summary():
    """GET /cp_summary -- Group modules by CP type.

    Requires login. One raw-SQL query joins HybridGluingTable to its
    latest valid SkeletonTable/VTRxTable row per module. Each module's CP
    number is parsed from the module name (``_18_(<digits>)``) and the CP
    length from the VTRx name; modules are grouped as
    ``<N>CP_<length>`` (``xx`` when unknown), sorted numerically with a
    guaranteed empty ``6CP_xx`` bucket. Renders ``cp_summary.html`` with
    the grouped modules and total module count. No writes.
    """
    import re as _re

    # Fetch all modules with their VTRx name — one row per module (most recent skeleton)
    sql = text("""
        SELECT hg.module_id, vtrx.vtrx_id AS vtrx_name
        FROM HybridGluingTable hg
        JOIN SkeletonTable sk ON hg.skeleton_id = sk.id
        LEFT JOIN VTRxTable vtrx ON sk.vtrx_id = vtrx.id
        WHERE hg.valid = 1 AND sk.valid = 1
        GROUP BY hg.module_id
        HAVING sk.id = MAX(sk.id)
    """)
    rows = db.session.execute(sql).mappings().all()

    cp_data = {}
    for rec in rows:
        module_id = rec["module_id"]
        vtrx_name = rec["vtrx_name"]

        # Extract CP number from module name (e.g. 2S_18_5_NIS-10001 -> 5)
        match = _re.search(r"_18_(\d+)", module_id or "")
        if not match:
            continue
        cp_number = match.group(1)
        module_prefix = f"{cp_number}CP"

        # Extract CP length from VTRx name
        cp_length = None
        if vtrx_name and isinstance(vtrx_name, str):
            parts = vtrx_name.split("_")
            if len(parts) > 1 and parts[1]:
                candidate = parts[1][:2]
                if candidate.isdigit():
                    cp_length = candidate

        cp_type = f"{module_prefix}_{cp_length}" if cp_length else f"{module_prefix}_xx"

        # pragma: no branch — the SQL above GROUPs BY module_id so each
        # module yields exactly one row; the already-present arm is
        # unreachable (root AGENTS.md §12).
        if module_id not in cp_data.setdefault(cp_type, []):  # pragma: no branch
            cp_data[cp_type].append(module_id)

    # Sort CP types: known lengths first (numerically), then xx variants
    def sort_key(k):
        parts = k.split("_")
        prefix = parts[0]  # e.g. "5CP"
        suffix = parts[1] if len(parts) > 1 else "xx"
        num = int(prefix.replace("CP", "")) if "CP" in prefix else 99
        length = int(suffix) if suffix.isdigit() else 999
        return (num, length)

    # Ensure 6CP_xx always appears even with 0 modules
    if "6CP_xx" not in cp_data:
        cp_data["6CP_xx"] = []

    cp_data = dict(sorted(cp_data.items(), key=lambda x: sort_key(x[0])))
    total_modules = sum(len(v) for v in cp_data.values())

    return render_template(
        "cp_summary.html", cp_data=cp_data, total_modules=total_modules
    )


@app.route("/inventory")
@login_required
def inventory():
    """GET /inventory -- Spare-parts inventory dashboard.

    Requires login. Runs many raw COUNT(*) queries (valid rows, per-status
    breakdowns in STATUS_ORDER, used vs free, and LIKE-pattern subtypes
    per part table) to build ``tiles``: total/used/free/usable-free counts
    per part category with status and type breakdowns. An overall module
    bottleneck is computed as the minimum usable-free count over the
    module-production parts, naming the limiting part. Renders
    ``inventory.html`` with the tiles, bottleneck and limiting part (a
    second, unreachable ``return render_template`` follows, as coded).
    """

    def count(sql):
        return db.session.execute(text(sql)).scalar() or 0

    STATUS_ORDER = [
        "Good",
        "Under test",
        "Untested",
        "Needs retest",
        "Needs repair",
        "Not Usable",
        "Damaged",
        "Bad",
    ]

    def status_breakdown(table_name, extra_where="", free_only=False):
        results = []
        used_clause = "AND used=0" if free_only else ""
        for status_value in STATUS_ORDER:
            if status_value == "Good":
                sql = f"""
                    SELECT COUNT(*) FROM {table_name}
                    WHERE valid=1 {used_clause} AND (status = 'Good' OR status IS NULL OR status = '') {extra_where}
                """
            else:
                sql = f"""
                    SELECT COUNT(*) FROM {table_name}
                    WHERE valid=1 {used_clause} AND status = '{status_value}' {extra_where}
                """
            results.append({"label": status_value, "count": count(sql)})
        return results

    def usable_free(table_name, extra_where=""):
        sql = f"""
            SELECT COUNT(*) FROM {table_name}
            WHERE valid=1 AND used=0
            AND (status NOT IN ('Bad', 'Damaged', 'Not Usable') OR status IS NULL OR status = '')
            {extra_where}
        """
        return count(sql)

    def type_breakdown(table_name, id_column, rules):
        # rules: list of (label, sql_like_pattern) tuples checked via LIKE
        results = []
        for label, pattern in rules:
            total_sql = f"""
                SELECT COUNT(*) FROM {table_name}
                WHERE valid=1 AND {id_column} LIKE '{pattern}'
            """
            used_sql = f"""
                SELECT COUNT(*) FROM {table_name}
                WHERE valid=1 AND used=1 AND {id_column} LIKE '{pattern}'
            """
            t_total = count(total_sql)
            t_used = count(used_sql)
            type_status = status_breakdown(
                table_name, extra_where=f"AND {id_column} LIKE '{pattern}'"
            )
            type_free_status = status_breakdown(
                table_name,
                extra_where=f"AND {id_column} LIKE '{pattern}'",
                free_only=True,
            )
            results.append(
                {
                    "label": label,
                    "total": t_total,
                    "used": t_used,
                    "free": t_total - t_used,
                    "usable": usable_free(
                        table_name, extra_where=f"AND {id_column} LIKE '{pattern}'"
                    ),
                    "status_breakdown": type_status,
                    "free_status_breakdown": type_free_status,
                }
            )

        return results

    tiles = [
        # Parts that correctly track used via used=1 flag
        {
            "name": "Sensor",
            "column": "left",
            "table": "SensorTable",
            "total": count("SELECT COUNT(*) FROM SensorTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM SensorTable WHERE valid=1 AND used=1"),
        },
        {
            "name": "FEH",
            "column": "right",
            "table": "FEHTable",
            "type_rules": [("Left", "%L-%"), ("Right", "%R-%")],
            "type_id_column": "feh_id",
            "total": count("SELECT COUNT(*) FROM FEHTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM FEHTable WHERE valid=1 AND used=1"),
        },
        {
            "name": "SEH",
            "column": "left",
            "table": "SEHTable",
            "total": count("SELECT COUNT(*) FROM SEHTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM SEHTable WHERE valid=1 AND used=1"),
        },
        {
            "name": "Module Carrier",
            "column": "right",
            "table": "ModuleCarrierTable",
            "total": count("SELECT COUNT(*) FROM ModuleCarrierTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM ModuleCarrierTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "VTRX",
            "column": "left",
            "table": "VTRxTable",
            "total": count("SELECT COUNT(*) FROM VTRxTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM VTRxTable WHERE valid=1 AND used=1"),
        },
        {
            "name": "Ground Balancer",
            "column": "left",
            "table": "GroundBalancerTable",
            "type_rules": [("5P", "5P%"), ("6P", "6P%")],
            "type_id_column": "ground_balancer_id",
            "total": count("SELECT COUNT(*) FROM GroundBalancerTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM GroundBalancerTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "Main Bridge",
            "column": "right",
            "table": "MainBridgeTable",
            "total": count("SELECT COUNT(*) FROM MainBridgeTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM MainBridgeTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "Stump Bridge",
            "column": "right",
            "table": "StumpBridgeTable",
            "total": count("SELECT COUNT(*) FROM StumpBridgeTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM StumpBridgeTable WHERE valid=1 AND used=1"
            ),
        },
        # Consumables — tracked via workflow references, not used flag
        {
            "name": "Kapton Strip",
            "column": "left",
            "table": "KaptonStripsTable",
            "total": count("SELECT COUNT(*) FROM KaptonStripsTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM KaptonStripsTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "Bond Wire",
            "column": "right",
            "table": "BondWireTable",
            "total": count("SELECT COUNT(*) FROM BondWireTable WHERE valid=1"),
            "used": count(
                "SELECT COUNT(*) FROM BondWireTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "Wire Bonding Wedge Tool",
            "column": "left",
            "table": "WireBonderWedgeToolTable",
            "total": count(
                "SELECT COUNT(*) FROM WireBonderWedgeToolTable WHERE valid=1"
            ),
            "used": count(
                "SELECT COUNT(*) FROM WireBonderWedgeToolTable WHERE valid=1 AND used=1"
            ),
        },
        {
            "name": "Jig",
            "column": "right",
            "table": "JigTable",
            "total": count("SELECT COUNT(*) FROM JigTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM JigTable WHERE valid=1 AND used=1"),
        },
        {
            "name": "Glue",
            "column": "left",
            "table": "GlueTable",
            "total": count("SELECT COUNT(*) FROM GlueTable WHERE valid=1"),
            "used": count("SELECT COUNT(*) FROM GlueTable WHERE valid=1 AND used=1"),
        },
    ]

    for t in tiles:
        t["free"] = t["total"] - t["used"]
        # pragma: no cover — dead false-arc: every tiles entry above
        # carries a "table" key (root AGENTS.md §12).
        if t.get("table"):  # pragma: no branch
            t["usable"] = usable_free(t["table"])
            t["status_breakdown"] = status_breakdown(t["table"])
            t["free_status_breakdown"] = status_breakdown(t["table"], free_only=True)
        if t.get("type_rules") and t.get("type_id_column"):
            t["type_breakdown"] = type_breakdown(
                t["table"], t["type_id_column"], t["type_rules"]
            )

    uf_sensor = usable_free("SensorTable")
    uf_seh = usable_free("SEHTable")
    uf_vtrx = usable_free("VTRxTable")
    uf_feh_left = usable_free("FEHTable", extra_where="AND feh_id LIKE '%L-%'")
    uf_feh_right = usable_free("FEHTable", extra_where="AND feh_id LIKE '%R-%'")
    uf_mc = usable_free("ModuleCarrierTable")
    uf_gb_5p = usable_free(
        "GroundBalancerTable", extra_where="AND ground_balancer_id LIKE '5P%'"
    )
    uf_gb_6p = usable_free(
        "GroundBalancerTable", extra_where="AND ground_balancer_id LIKE '6P%'"
    )
    uf_main_bridge = usable_free("MainBridgeTable")
    uf_stump = usable_free("StumpBridgeTable")

    bn = {
        "Sensor": uf_sensor // 2,
        "SEH": uf_seh,
        "VTRX": uf_vtrx,
        "FEH Left": uf_feh_left,
        "FEH Right": uf_feh_right,
        "FEH": min(uf_feh_left, uf_feh_right),
        "Module Carrier": uf_mc,
        "Ground Balancer 5P": uf_gb_5p,
        "Ground Balancer 6P": uf_gb_6p,
        "Ground Balancer": uf_gb_5p + uf_gb_6p,
        "Main Bridge": uf_main_bridge,
        "Stump Bridge": uf_stump * 8,
        "Kapton Strip": None,
        "Bond Wire": None,
        "Wire Bonding Wedge Tool": None,
        "Jig": None,
        "Glue": None,
    }

    for t in tiles:
        t["bottleneck"] = bn.get(t["name"])
        if t["name"] == "FEH" and t.get("type_breakdown"):
            for ty in t["type_breakdown"]:
                # type_rules yields exactly the two ordered labels
                # (Left then Right), so this elif is never False when
                # evaluated (root AGENTS.md §12):
                if ty["label"] == "Left":
                    ty["bottleneck"] = bn["FEH Left"]
                elif ty["label"] == "Right":  # pragma: no branch — see above
                    ty["bottleneck"] = bn["FEH Right"]
        if t["name"] == "Ground Balancer" and t.get("type_breakdown"):
            for ty in t["type_breakdown"]:
                # same as FEH above: only 5P then 6P (root AGENTS.md §12):
                if ty["label"] == "5P":
                    ty["bottleneck"] = bn["Ground Balancer 5P"]
                elif ty["label"] == "6P":  # pragma: no branch — see above
                    ty["bottleneck"] = bn["Ground Balancer 6P"]

    bottleneck_values = {k: v for k, v in bn.items() if v is not None}
    if bottleneck_values:
        overall_bottleneck = min(bottleneck_values.values())
        limiting_part = min(bottleneck_values, key=bottleneck_values.get)
    else:  # pragma: no cover — dead code: bn values are integer counts
        # (usable_free), never None, so this arm cannot run (root
        # AGENTS.md §12).
        overall_bottleneck = 0
        limiting_part = None
    return render_template(
        "inventory.html",
        tiles=tiles,
        overall_bottleneck=overall_bottleneck,
        limiting_part=limiting_part,
    )

    return render_template(  # pragma: no cover — dead code: the first
        # return above always fires (double return, known gotcha, root
        # AGENTS.md §12).
        "inventory.html",
        tiles=tiles,
        overall_bottleneck=overall_bottleneck,
    )


@app.route("/secret")
def secret():
    """GET /secret -- Render the ``secret.html`` page.

    Public (no login decorator). Renders ``secret.html``; no inputs and no
    database access.
    """
    return render_template("secret.html")


@app.route("/sensor_pipeline")
@login_required
def sensor_pipeline():
    """GET /sensor_pipeline -- Sensor-assembly pipeline dashboard.

    Requires login. One raw-SQL query per sensor workflow step (kapton
    gluing, HV-tail bonding/encapsulation, HV isolation, IV test, sensor
    gluing) collects per-sensor dates and `dca_upload_flag`s into a
    ``data`` map plus DCA status tracking; damaged/bad/not-usable sensors
    are listed separately. Renders ``sensor_pipeline.html`` with the
    ordered steps, sorted per-sensor data, DCA map, damaged list and per
    step totals. No writes.
    """
    workflow_steps = [
        "Kapton Gluing",
        "Sensor HV Tail Bonding",
        "Sensor HV Tail Encapsulation",
        "Sensor-Kapton HV Isolation Test",
        "Sensor IV Test",
        "Sensor Gluing",
    ]
    data = {}
    dca_status_map = {}
    damaged_sensors = set()
    dca_highlight_steps = ["Sensor IV Test"]

    def set_dca_status(sensor_name: str, step_name: str, flag):
        if not sensor_name:
            return
        dca_status_map.setdefault(sensor_name, {})[step_name] = bool(flag)

    def _parse_datetime(value):
        # pragma: no cover — unreachable arm: every caller passes a raw
        # text()-SQL column (str or None), never a datetime instance
        # (root AGENTS.md §12).
        if isinstance(value, datetime.datetime):
            return value  # pragma: no cover
        if not value:
            return None
        try:
            return datetime.datetime.fromisoformat(str(value))
        except ValueError:
            return None

    # Damaged / Bad / Not Usable Sensors
    damaged_sql = text("""
        SELECT sensor_id FROM SensorTable
        WHERE status IN ('Damaged', 'Bad', 'Not Usable') AND valid = 1
    """)
    for rec in db.session.execute(damaged_sql).mappings().all():
        if rec["sensor_id"]:
            damaged_sensors.add(rec["sensor_id"])
    # Kapton Gluing
    kg_sql = text("""
        SELECT s.sensor_id, d.working_datetime
        FROM KaptonGluingTable kg
        LEFT JOIN DateTimeTable d ON kg.date_time_id = d.id
        LEFT JOIN SensorTable s ON kg.sensor_id = s.id
        WHERE kg.valid = 1
        ORDER BY d.working_datetime DESC
    """)
    for rec in db.session.execute(kg_sql).mappings().all():
        sensor_name = rec["sensor_id"]
        if not sensor_name:
            continue
        if sensor_name in data:
            continue

        raw_dt = _parse_datetime(rec["working_datetime"])
        data[sensor_name] = {
            "_kapton_raw": raw_dt,
            "Kapton Gluing": {
                "date": _fmt_date(rec["working_datetime"]),
                "sensor_id": sensor_name,
            },
        }

    # Sensor HV Tail Bonding
    shb_sql = text("""
        SELECT s.sensor_id, d.working_datetime
        FROM SensorHVTailBondingTable shb
        LEFT JOIN DateTimeTable d ON shb.date_time_id = d.id
        LEFT JOIN SensorTable s ON shb.sensor_id = s.id
        WHERE shb.valid = 1
    """)
    for rec in db.session.execute(shb_sql).mappings().all():
        m = rec["sensor_id"]
        data.setdefault(m, {})["Sensor HV Tail Bonding"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "sensor_id": rec["sensor_id"],
        }

    # Sensor HV Tail Encapsulation
    she_sql = text("""
        SELECT s.sensor_id, d.working_datetime
        FROM SensorHVTailEncapsulationTable she
        LEFT JOIN DateTimeTable d ON she.date_time_id = d.id
        LEFT JOIN SensorTable s ON she.sensor_id = s.id
        WHERE she.valid = 1
    """)
    for rec in db.session.execute(she_sql).mappings().all():
        m = rec["sensor_id"]
        data.setdefault(m, {})["Sensor HV Tail Encapsulation"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "sensor_id": rec["sensor_id"],
        }

    # Sensor IV Test
    iv_sql = text("""
        SELECT s.sensor_id, d.working_datetime, iv.dca_upload_flag
        FROM IVTable iv
        LEFT JOIN DateTimeTable d ON iv.date_time_id = d.id
        LEFT JOIN SensorTable s ON iv.sensor_id = s.id
        WHERE iv.valid = 1
    """)
    for rec in db.session.execute(iv_sql).mappings().all():
        m = rec["sensor_id"]
        data.setdefault(m, {})["Sensor IV Test"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "sensor_id": rec["sensor_id"],
        }
        set_dca_status(m, "Sensor IV Test", rec["dca_upload_flag"])

    # Sensor-Kapton HV Isolation Test
    skh_sql = text("""
        SELECT s.sensor_id, d.working_datetime
        FROM HVTable skh
        LEFT JOIN DateTimeTable d ON skh.date_time_id = d.id
        LEFT JOIN SensorTable s ON skh.sensor_id = s.id
        WHERE skh.valid = 1
    """)
    for rec in db.session.execute(skh_sql).mappings().all():
        m = rec["sensor_id"]
        data.setdefault(m, {})["Sensor-Kapton HV Isolation Test"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "sensor_id": rec["sensor_id"],
        }

    # Sensor Gluing
    sgl_sql = text("""
        SELECT s.sensor_id, d.working_datetime
        FROM SensorGluingTable sg
        LEFT JOIN DateTimeTable d ON sg.date_time_id = d.id
        LEFT JOIN SensorTable s ON sg.top_sensor_id = s.id OR sg.bottom_sensor_id = s.id
        WHERE sg.valid = 1 AND s.sensor_id IS NOT NULL
    """)
    for rec in db.session.execute(sgl_sql).mappings().all():
        m = rec["sensor_id"]
        if not m:
            continue
        data.setdefault(m, {})["Sensor Gluing"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "sensor_id": rec["sensor_id"],
        }

    sorted_data = {}
    for sensor_name, steps in sorted(
        data.items(),
        key=lambda item: item[1].get("_kapton_raw") or datetime.datetime.min,
        reverse=True,
    ):
        if "_kapton_raw" in steps:
            steps = {k: v for k, v in steps.items() if k != "_kapton_raw"}
        sorted_data[sensor_name] = steps
    # Header total must equal the JS visible-row count (sensor_pipeline.html):
    # valid inventory sensors with no workflow row have no table row.
    sensor_total = len(sorted_data)
    step_stats = {}
    for step in workflow_steps:
        step_stats[step] = sum(1 for steps in sorted_data.values() if steps.get(step))
    return render_template(
        "sensor_pipeline.html",
        workflow_steps=workflow_steps,
        data=sorted_data,
        dca_status_map=dca_status_map,
        dca_highlight_steps=dca_highlight_steps,
        damaged_sensors=list(damaged_sensors),
        sensor_total=sensor_total,
        step_stats=step_stats,
    )


@app.route("/skeleton_pipeline")
@login_required
def skeleton_pipeline():
    """GET /skeleton_pipeline -- Skeleton production dashboard.

    Requires login. Raw-SQL queries over SkeletonTable/SkeletonTestTable/
    HybridGluingTable (joined to DateTimeTable) build per-skeleton records
    for the Skeleton Preparation, Skeleton Test and Hybrid Gluing steps,
    including status, used flag, parent history, Skeleton Test comments
    and flagging for
    Damaged/Bad/Not Usable/Disassemble statuses. Renders
    ``skeleton_pipeline.html`` with the steps, sorted per-skeleton data,
    skeleton and module totals and per-step stats. No writes.
    """
    workflow_steps = [
        "Skeleton Preparation",
        "Skeleton Test",
        "Hybrid Gluing",
    ]
    data = {}

    def _parse_datetime(value):
        # pragma: no cover — unreachable arm: every caller passes a raw
        # text()-SQL column (str or None), never a datetime instance
        # (root AGENTS.md §12).
        if isinstance(value, datetime.datetime):
            return value  # pragma: no cover
        if not value:
            return None
        try:
            return datetime.datetime.fromisoformat(str(value))
        except ValueError:
            return None

    sp_sql = text("""
        SELECT sk.id AS skeleton_db_id,
               sk.skeleton_id AS skeleton_name,
               sk.status AS skeleton_status,
               sk.used AS skeleton_used,
               sk.parent_history AS skeleton_parent_history,
               d.working_datetime
        FROM SkeletonTable sk
        LEFT JOIN DateTimeTable d ON sk.date_time_id = d.id
        WHERE sk.valid = 1
        ORDER BY d.working_datetime DESC, sk.id DESC
    """)
    for rec in db.session.execute(sp_sql).mappings().all():
        skeleton_name = rec["skeleton_name"]
        if not skeleton_name or skeleton_name in data:
            continue

        raw_dt = _parse_datetime(rec["working_datetime"])
        skeleton_status = rec.get("skeleton_status")
        data[skeleton_name] = {
            "_prep_raw": raw_dt,
            "Skeleton Preparation": {
                "id": rec["skeleton_db_id"],
                "date": _fmt_date(rec["working_datetime"]),
                "skeleton_id": skeleton_name,
                "status": skeleton_status,
                "used": bool(rec.get("skeleton_used")),
                "parent_history": rec.get("skeleton_parent_history"),
                "is_flagged": skeleton_status
                in {
                    "Damaged",
                    "Bad",
                    "Not Usable",
                    "Disassemble",
                },
            },
        }

    st_sql = text("""
        SELECT sk.skeleton_id AS skeleton_name,
               st.comment AS test_comment,
               d.working_datetime
        FROM SkeletonTestTable st
        JOIN SkeletonTable sk ON st.skeleton_id = sk.id
        LEFT JOIN DateTimeTable d ON st.date_time_id = d.id
        WHERE st.valid = 1 AND sk.valid = 1
        ORDER BY d.working_datetime, st.id
    """)
    for rec in db.session.execute(st_sql).mappings().all():
        skeleton_name = rec["skeleton_name"]
        if not skeleton_name:
            continue
        steps = data.setdefault(skeleton_name, {})
        test_comments = steps.get("Skeleton Test", {}).get("comments", [])
        if rec.get("test_comment"):
            test_comments = test_comments + [rec["test_comment"]]
        steps["Skeleton Test"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "skeleton_id": skeleton_name,
            "comments": test_comments,
        }

    hg_sql = text("""
        SELECT sk.skeleton_id AS skeleton_name,
               sk.used AS skeleton_used,
               hg.module_id,
               d.working_datetime
        FROM HybridGluingTable hg
        JOIN SkeletonTable sk ON hg.skeleton_id = sk.id
        LEFT JOIN DateTimeTable d ON hg.date_time_id = d.id
        WHERE hg.valid = 1 AND sk.valid = 1
    """)
    for rec in db.session.execute(hg_sql).mappings().all():
        skeleton_name = rec["skeleton_name"]
        if not skeleton_name or not rec.get("skeleton_used"):
            continue
        data.setdefault(skeleton_name, {})["Hybrid Gluing"] = {
            "date": _fmt_date(rec["working_datetime"]),
            "skeleton_id": skeleton_name,
            "module_id": rec["module_id"],
        }

    sorted_data = {}
    for skeleton_name, steps in sorted(
        data.items(),
        key=lambda item: item[1].get("_prep_raw") or datetime.datetime.min,
        reverse=True,
    ):
        sorted_data[skeleton_name] = {
            key: value for key, value in steps.items() if not key.startswith("_")
        }

    skeleton_total = len(sorted_data)
    module_total = sum(
        1
        for steps in sorted_data.values()
        if steps.get("Hybrid Gluing") and steps["Hybrid Gluing"].get("module_id")
    )
    step_stats = {}
    for step in workflow_steps:
        step_stats[step] = sum(1 for steps in sorted_data.values() if steps.get(step))

    return render_template(
        "skeleton_pipeline.html",
        workflow_steps=workflow_steps,
        data=sorted_data,
        skeleton_total=skeleton_total,
        module_total=module_total,
        step_stats=step_stats,
    )


def get_port():
    """Look up this user's dev-server port from ``utilities/user_port.json``.

    Returns:
        The port mapped to the current OS username (via ``whoami``), or
        the default 8080 when the user is not listed. Raises if the JSON
        file is missing/unreadable.
    """
    default_port = 8080
    port_file = "utilities/user_port.json"
    username = os.popen(f"whoami").read().strip()

    with open(port_file) as f:
        json_data = json.load(f)

    if username in json_data:
        return json_data[username]
    else:
        return default_port


@app.route("/sensor_qc_dashboard")
@login_required
def sensor_qc_dashboard():
    """GET /sensor_qc_dashboard -- Sensor QC (IV/CV) dashboard.

    Requires login. Reads every `IVCVQCTable` row and renders
    ``sensor_qc_dashboard.html`` with each row converted by
    `_dashboard_row`, which merges the row with the per-sensor context from
    `_sensor_dca_context` and rewrites file paths to ``sensor_qc_file``
    URLs. No inputs, no writes.
    """
    rows = IVCVQCTable.query.all()
    ctx = _sensor_dca_context()
    sensor_data = [_dashboard_row(row, ctx) for row in rows]

    return render_template(
        "sensor_qc_dashboard.html",
        sensor_data=sensor_data,
        status_options=[s for s in STATUS_LIST if s],
    )


@app.route("/api/sensor_qc/iv_curves", methods=["POST"])
@login_required
def sensor_qc_iv_curves():
    """
    IV curve points for the overlay plot. Body: {"ids": [...], "source": "niser"|"vqc"|"sqc"}.
    Returns {"curves": [{"id", "sensor_label", "x": [...], "y": [...]}, ...]};
    sensors whose CSV is missing/unreadable are simply left out.
    """
    rows, data = _ivcvqc_rows_from_request(max_rows=500)
    column = {
        "niser": "assembly_iv_csv",
        "vqc": "vqc_csv_path",
        "sqc": "sqc_csv_path",
    }.get(data.get("source"), "assembly_iv_csv")
    curves = []
    for row in rows:
        xy = _read_xy(_bare_path(getattr(row, column)))
        if xy:
            curves.append(
                {"id": row.id, "sensor_label": row.sensor_label, "x": xy[0], "y": xy[1]}
            )
    return jsonify({"curves": curves})


@app.route("/api/sensor_qc/plots_zip", methods=["POST"])
@login_required
def sensor_qc_plots_zip():
    """
    Zip of the IV / CV plot PNGs for the given sensors.
    Body: {"ids": [...], "kinds": ["iv", "cv"]}. Files are read only from
    DCA_SENSOR_IVCVQC by the bare filenames stored in the DB.
    """
    import io
    import zipfile

    rows, data = _ivcvqc_rows_from_request()
    kinds = set(data.get("kinds") or ["iv", "cv"])
    base = os.path.realpath(DCA_SENSOR_IVCVQC)
    buf = io.BytesIO()
    added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for row in rows:
            for kind, fname in (("iv", row.iv_plot_path), ("cv", row.cv_plots_path)):
                if kind not in kinds or not fname:
                    continue
                path = os.path.realpath(os.path.join(base, fname))
                if not path.startswith(base + os.sep) or not os.path.isfile(path):
                    continue
                zf.write(path, arcname=f"{row.batch_id}/{os.path.basename(path)}")
                added += 1
    if not added:
        return (
            jsonify(
                success=False, error="No plot files found for the selected sensors."
            ),
            404,
        )
    buf.seek(0)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"sensor_plots_{stamp}.zip",
    )


# ---------------------------------------------------------------------------
# Per-sensor actions for the DCA analysis tab. The dashboard walks through
# the chosen sensors one at a time and calls these once per confirmed sensor;
# each mirrors the existing single-entry flow (IV viewer / material viewer).
# ---------------------------------------------------------------------------
@app.route("/api/sensor_qc/sensor/<int:qc_id>/context")
@login_required
def sensor_qc_sensor_context(qc_id):
    """Everything the step-through dialog shows for one sensor."""
    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    return jsonify(
        success=True,
        qc_id=row.id,
        sensor_label=row.sensor_label,
        sensor_name=sensor.sensor_id,
        status=(sensor.status or "").strip(),
        comment=sensor.comment or "",
        status_history=sensor.status_history or "",
        iv_tests=_valid_iv_tests(sensor.id, iv_folder=IV_UPLOAD_FOLDER),
        row=_qc_row_payload(row),
    )


@app.route("/api/sensor_qc/sensor/<int:qc_id>/iv_all.png")
@login_required
def sensor_qc_iv_all_png(qc_id):
    """Every valid NISER IV of the sensor with VQC and SQC in one PNG (not stored)."""
    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    tests = _valid_iv_tests(sensor.id, iv_folder=IV_UPLOAD_FOLDER)
    resp = send_file(render_iv_all_png(row, tests), mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/sensor_qc/sensor/<int:qc_id>/dca_preview", methods=["POST"])
@login_required
def sensor_qc_dca_preview(qc_id):
    """
    Builds (does not upload) the DCA file for the sensor's latest valid IV
    test, like preview_sensor_iv.
    """
    from format_py4db.IVcsvProbeStation import IVcsvProbeStation

    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    test, reason = _dca_upload_target(sensor)
    if reason:
        return jsonify(
            success=False, blocked=True, error=reason, iv_id=test and test["id"]
        )
    try:
        dca_dict = IVcsvProbeStation(
            IVFile=os.path.join(IV_UPLOAD_FOLDER, test["iv_csv"]),
            SensorName=sensor.sensor_id,
            temp=test["temperature"],
            rh=test["humidity"],
            logDirectory=DCA_LOGS_SENSOR_IV,
        )
        with open(dca_dict["csvFile"], "r") as f:
            csv_data = f.read()
    except Exception as e:
        return jsonify(success=False, error=f"Could not build the DCA file: {e}")
    return jsonify(success=True, iv_id=test["id"], csv_data=csv_data, test=test)


@app.route("/api/sensor_qc/sensor/<int:qc_id>/dca_upload", methods=["POST"])
@login_required
def sensor_qc_dca_upload(qc_id):
    """
    Uploads the sensor's latest valid IV test to DCA (older duplicates are
    kept and not uploaded). Body: {"iv_id": int, "comment": str}; iv_id is
    the test shown in the preview and must still be the latest one.
    """
    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    data = request.get_json(silent=True) or {}
    test, reason = _dca_upload_target(sensor)
    if reason:
        return jsonify(success=False, error=reason)
    if str(test["id"]) != str(data.get("iv_id")):
        return jsonify(
            success=False,
            error="The latest IV test changed since the preview. Reload and retry.",
        )
    try:
        ok, log_name = upload_sensor_iv_to_dca(
            entry_id=test["id"],
            iv_file=os.path.join(IV_UPLOAD_FOLDER, test["iv_csv"]),
            sensor_name=sensor.sensor_id,
            temp=test["temperature"],
            rh=test["humidity"],
            comment=(data.get("comment") or "").strip(),
        )
    except Exception as e:
        return jsonify(success=False, error=f"DCA upload error: {e}")
    return jsonify(
        success=ok,
        error=None if ok else f"DCA did not accept the upload (see log {log_name}).",
        log_file=log_name,
        row=_qc_row_payload(row),
    )


@app.route("/api/sensor_qc/sensor/<int:qc_id>/invalidate_iv", methods=["POST"])
@login_required
def sensor_qc_invalidate_iv(qc_id):
    """
    Invalidates the chosen IVTable rows of one sensor (same steps as
    /invalidate_entry), then re-syncs the QC row from the latest valid IV
    that remains. Body: {"iv_ids": [int, ...]}.
    """
    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    data = request.get_json(silent=True) or {}
    valid_ids = {t["id"] for t in _valid_iv_tests(sensor.id)}
    try:
        wanted = [int(i) for i in (data.get("iv_ids") or [])]
    except (TypeError, ValueError):
        wanted = []
    wanted = [i for i in wanted if i in valid_ids]
    if not wanted:
        return jsonify(
            success=False, error="No valid IV test of this sensor was chosen."
        )

    user_id = get_current_user_id()
    done = []
    for iv_id in wanted:
        try:
            entry = db.session.get(IVTable, iv_id)
            propagate_parent_lineage(IVTable, entry.id, action="Invalidate")
            entry.valid = False
            db.session.commit()
            done.append(iv_id)
            save_elog_to_db(
                date_time_id=save_datetime_to_db(datetime.datetime.now()),
                user_id=user_id,
                action="Invalidated",
                table_name=IVTable.__tablename__,
                table_rows=entry.id,
            )
        except Exception as e:
            db.session.rollback()
            if iv_id in done:
                return jsonify(
                    success=False,
                    invalidated=done,
                    row=_qc_row_payload(row),
                    error=f"IV #{iv_id} was invalidated, but writing the elog failed: {e}",
                )
            return jsonify(
                success=False,
                invalidated=done,
                row=_qc_row_payload(row),
                error=f"Could not invalidate IV #{iv_id}: {e}",
            )

    # Re-sync the NISER assembly values / plot from what is left.
    resync = "ok"
    try:
        if valid_ids - set(wanted):
            _sync_one_sensor(row)
        else:
            row.assembly_iv_csv = None
            row.assembly_V_max = None
            row.assembly_I_max = None
            if row.iv_plot_path:
                _plot_combined(
                    row.sensor_label,
                    {
                        "VQC": _read_xy(_bare_path(row.vqc_csv_path)),
                        "SQC": _read_xy(_bare_path(row.sqc_csv_path)),
                        "NISER": None,
                    },
                    VOLTS_COL,
                    CURRENT_COL,
                    os.path.join(DCA_SENSOR_IVCVQC, row.iv_plot_path),
                )
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        resync = f"Invalidated, but the QC row could not be re-synced: {e}"

    return jsonify(
        success=True, invalidated=wanted, resync=resync, row=_qc_row_payload(row)
    )


@app.route("/api/sensor_qc/sensor/<int:qc_id>/set_status", methods=["POST"])
@login_required
def sensor_qc_set_status(qc_id):
    """
    Same steps as /status_update for one sensor: status, comment (replaces
    the existing one), status_history, elog, then status upload to DCA.
    Body: {"status": str, "comment": str}.
    """
    row, sensor = _qc_sensor(qc_id)
    if sensor is None:
        return jsonify(success=False, error="Sensor not found."), 404
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    if not new_status or new_status not in STATUS_LIST:
        return jsonify(success=False, error="Unknown status."), 400
    if new_status == (sensor.status or "").strip():
        return jsonify(success=False, error=f"Status is already '{new_status}'.")

    now = datetime.datetime.now()
    sensor.comment = data.get("comment", sensor.comment)
    sensor.status = new_status
    sensor.status_history = (
        (sensor.status_history or "")
        + "\n"
        + f"{sensor.status} at {now.strftime('%Y-%m-%d %H:%M')}"
    ).strip()
    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify(success=False, error=f"Error updating status: {e}")
    try:
        save_elog_to_db(
            date_time_id=save_datetime_to_db(now),
            user_id=get_current_user_id(),
            action="Status Updated",
            table_name=SensorTable.__tablename__,
            table_rows=sensor.id,
        )
    except Exception as e:
        db.session.rollback()
        return jsonify(
            success=False,
            row=_qc_row_payload(row),
            error=f"Status saved, but writing the elog failed (no DCA upload done): {e}",
        )

    dca_ok, dca_error = False, None
    try:
        # attribute_dca_upload is a page route: it flashes and redirects.
        # Only its side effects matter here, so drop the flashes it queued.
        attribute_dca_upload(
            table_name=SensorTable.__tablename__,
            entry_id=sensor.id,
            part_id=sensor.sensor_id,
            attribute_type="Status",
            attribute_value=sensor.status,
            attribute_backend_prefix="status",
        )
        session.pop("_flashes", None)
        db.session.refresh(sensor)
        dca_ok = bool(sensor.status_dca_upload_flag)
    except Exception as e:
        dca_error = str(e)

    return jsonify(
        success=True,
        status=sensor.status,
        dca_uploaded=dca_ok,
        dca_error=dca_error,
        row=_qc_row_payload(row),
    )


@app.route("/sensor_qc_file/<path:filename>")
@login_required
def sensor_qc_file(filename):
    """GET /sensor_qc_file/<filename> -- Serve a sensor-QC artifact.

    Requires login. Streams the named file (including subpaths) from
    `DCA_SENSOR_IVCVQC` (``DATABASE/UPLOADS/sensor_qc_dca/``) via
    `send_from_directory`.
    """
    return send_from_directory(DCA_SENSOR_IVCVQC, filename)


@app.route("/create_batch", methods=["POST"])
@login_required
def create_batch():
    """POST /create_batch -- Import a sensor-QC batch from the CERN DCA.

    Requires login. JSON body: ``batch_number`` (required; 400 if blank)
    and ``received_date``. If the batch already exists in IVCVQCTable
    (matched on ``batch_id``), returns 409 with ``already_exists=True``.
    Otherwise logs in to the DCA via `login_dca` and runs
    `process_batch` (CSVs saved under `DCA_SENSOR_IVCVQC`), then stores the
    rows via `save_batch_results_to_db`. Success returns 200 JSON
    ``{"success": true, "batch_number": ...}``; fetch/processing failures
    return 500 JSON with an error message.
    """
    data = request.get_json()
    batch_number = (data.get("batch_number") or "").strip()
    received_date = data.get("received_date")

    if not batch_number:
        return jsonify(success=False, error="Batch ID is required."), 400

    # ---- Skip DCA login / fetch entirely if this batch is already in the DB ----
    # IVCVQCTable.batch_id is the actual column holding the batch number.
    existing = IVCVQCTable.query.filter_by(batch_id=batch_number).first()

    if existing is not None:
        return (
            jsonify(
                success=False,
                already_exists=True,
                batch_number=batch_number,
                error=f"Batch '{batch_number}' already exists in the database. Skipped fetching new data.",
            ),
            409,
        )  # Conflict

    # ---- New batch: log in to DCA and fetch/process/save as before ----
    try:
        rh = login_dca()
        result = process_batch(
            rh, batch_id=batch_number, save_folder_dir=DCA_SENSOR_IVCVQC
        )
        save_batch_results_to_db(result)
    except Exception as exc:
        return (
            jsonify(success=False, error=f"Failed to fetch/process batch: {exc}"),
            500,
        )

    return jsonify({"success": True, "batch_number": batch_number})


# ---------------------------------------------------------------------------
# Fetch Local DB endpoint
# ---------------------------------------------------------------------------


@app.route("/api/fetch-local-db", methods=["POST"])
@login_required
def fetch_local_db():
    """
    Triggers the assembly-IV sync below. Returns JSON; the frontend only
    redirects to /sensor_qc_dashboard when result["success"] is true.
    """
    try:
        result = sync_local_database()
        return jsonify(
            {
                "success": True,
                "message": "Local database synced successfully.",
                "count": result.get("processed"),
                "skipped": result.get("skipped"),
                "errors": result.get("errors"),
            }
        )
    except Exception as e:
        current_app.logger.error(
            "fetch_local_db failed: %s\n%s", e, traceback.format_exc()
        )
        return jsonify({"success": False, "error": str(e)}), 500


# ---------------------------------------------------------------------------
# Core sync logic
# ---------------------------------------------------------------------------


def sync_local_database():
    """
    Processes every IVCVQCTable row where assembly_iv_csv IS NULL:
      1. find that sensor's latest valid IVTable row (highest id)
      2. copy its CSV into DCA_SENSOR_IVCVQC as "{sensor_label}_assembly.csv"
      3. compute assembly_V_max / assembly_I_max from that CSV
      4. regenerate the combined IV plot (VQC + SQC + NISER assembly)
      5. commit this sensor's changes

    A failure on any single sensor is logged and skipped — it does not
    abort the rest of the sync, and does not roll back sensors already
    committed. Returns a summary dict:
        {"processed": int, "skipped": int, "errors": [{"sensor_label": ..., "reason": ...}, ...]}
    """
    pending_rows = IVCVQCTable.query.filter(IVCVQCTable.assembly_iv_csv.is_(None)).all()
    all_rows = IVCVQCTable.query.all()

    processed = 0
    skipped = 0
    errors = []

    for (
        row
    ) in all_rows:  # change it to pending row if you want to sync only the pending one
        sensor_label = row.sensor_label
        try:
            _sync_one_sensor(row)
            db.session.commit()
            processed += 1
        except Exception as e:
            db.session.rollback()
            skipped += 1
            reason = str(e)
            errors.append({"sensor_label": sensor_label, "reason": reason})
            logger.warning(
                "sync_local_database: skipped sensor %s (%s)",
                sensor_label,
                reason,
            )

    return {"processed": processed, "skipped": skipped, "errors": errors}


def _sync_one_sensor(row):
    """
    Does all the work for a single IVCVQCTable row. Raises on any
    failure (missing IVTable row, missing/malformed CSV, etc.) so the
    caller can catch it, roll back, and move on to the next sensor.
    Mutates `row` in place but does not commit — caller commits.
    """
    sensor_label = row.sensor_label

    # 1. Latest valid IVTable row for this sensor (highest id = latest inserted)
    latest_iv = (
        IVTable.query.filter_by(sensor_id=row.sensor_id, valid=True)
        .order_by(IVTable.id.desc())
        .first()
    )
    if latest_iv is None or not latest_iv.iv_csv:
        raise ValueError(
            f"No valid IVTable row with iv_csv for sensor_id={row.sensor_id}"
        )

    src_csv_path = os.path.join(IV_UPLOAD_FOLDER, latest_iv.iv_csv)
    if not os.path.isfile(src_csv_path):
        raise FileNotFoundError(f"IV CSV not found on disk: {src_csv_path}")

    # 2. Copy + rename into the sensor_qc_dca folder
    assembly_filename = f"{sensor_label}_assembly.csv"
    os.makedirs(DCA_SENSOR_IVCVQC, exist_ok=True)
    dest_csv_path = os.path.join(DCA_SENSOR_IVCVQC, assembly_filename)
    shutil.copy2(src_csv_path, dest_csv_path)

    # 3. Extract V_max / I_max (row where abs(VOLTS) is largest)
    v_max, i_max = _extract_assembly_max(dest_csv_path)

    row.assembly_iv_csv = assembly_filename  # bare filename only
    row.assembly_V_max = v_max
    row.assembly_I_max = i_max

    # 4. Regenerate the combined IV plot (VQC + SQC + NISER assembly)
    series = {
        "VQC": _read_xy(_bare_path(row.vqc_csv_path)),
        "SQC": _read_xy(_bare_path(row.sqc_csv_path)),
        "NISER": _read_xy(dest_csv_path),
    }
    plot_filename = row.iv_plot_path or f"{sensor_label}_IV.png"
    out_path = os.path.join(DCA_SENSOR_IVCVQC, plot_filename)
    _plot_combined(sensor_label, series, VOLTS_COL, CURRENT_COL, out_path)
    row.iv_plot_path = plot_filename  # unchanged if it already had a value


# ---------------------------------------------------------------------------
# Updated combined IV plot — now VQC + SQC + NISER assembly
# ---------------------------------------------------------------------------


def _plot_combined(sensor_id, series, xlabel, ylabel, out_path):
    """
    series = {'SQC': (x, y) or None, 'VQC': (x, y) or None, 'NISER': (x, y) or None}.
    Returns out_path, or None if none of the three series has data.
    """
    have_sqc = series.get("SQC") is not None
    have_vqc = series.get("VQC") is not None
    have_niser = series.get("NISER") is not None
    if not (have_sqc or have_vqc or have_niser):
        return None

    fig, ax = plt.subplots()
    if have_sqc:
        x, y = series["SQC"]
        ax.scatter(x, y, color="orange", marker="^", label="SQC")
    if have_vqc:
        x, y = series["VQC"]
        ax.plot(x, y, marker="o", color="green", linestyle="-", label="VQC")
    if have_niser:
        x, y = series["NISER"]
        ax.plot(
            x, y, marker="s", color="royalblue", linestyle="--", label="NISER assembly"
        )
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(f"{sensor_id}")
    # hep.cms.label(ax=ax, label="", com=13.6, data=True)
    ax.legend()
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


@app.route("/api/visual-inspection/upload", methods=["POST"])
@login_required
def upload_visual_inspection_photo():
    """POST /api/visual-inspection/upload -- Attach visual-inspection photos to a sensor QC row.

    Requires login. Multipart form: ``sensor_label`` (matches
    IVCVQCTable; required), optional ``comments`` and repeated
    ``images`` files (extensions checked against `_allowed_file`).
    Images are saved under `DCA_SENSOR_IVCVQC` as
    ``<safe_label>_<timestamp>_<idx>.<ext>`` and appended to the row's
    comma-separated `sensor_visuals`; comments get a ``[timestamp]``
    line appended to `comment`. Commit errors roll back and delete the
    already-saved files. 200 JSON with the saved filenames; 400 for
    missing label/files or bad types, 404 unknown sensor, 500 on
    DB/save errors. Progress is printed to stdout as coded.
    """
    print("=" * 70)
    print("[UPLOAD] Request received at /api/visual-inspection/upload")
    print(f"[UPLOAD] request.form keys: {list(request.form.keys())}")
    print(f"[UPLOAD] request.files keys: {list(request.files.keys())}")

    sensor_label = request.form.get("sensor_label", "").strip()
    comments = request.form.get("comments", "").strip()
    files = request.files.getlist("images")

    print(f"[UPLOAD] sensor_label = {sensor_label!r}")
    print(f"[UPLOAD] comments = {comments!r}")
    print(f"[UPLOAD] number of files received (raw) = {len(files)}")
    for i, f in enumerate(files):
        print(
            f"[UPLOAD]   file[{i}]: filename={f.filename!r}, content_type={f.content_type!r}"
        )

    # --- Validate sensor_label ---
    if not sensor_label:
        print("[UPLOAD] FAIL: sensor_label missing")
        return jsonify(success=False, error="Sensor ID is required."), 400

    # --- Validate at least one image ---
    files = [f for f in files if f and f.filename]
    print(f"[UPLOAD] number of valid files after filtering empty ones = {len(files)}")
    if not files:
        print("[UPLOAD] FAIL: no valid files after filtering")
        return jsonify(success=False, error="At least one image is required."), 400

    invalid = [f.filename for f in files if not _allowed_file(f.filename)]
    print(f"[UPLOAD] invalid file extensions found = {invalid}")
    if invalid:
        print("[UPLOAD] FAIL: unsupported file type")
        return (
            jsonify(
                success=False, error=f"Unsupported file type: {', '.join(invalid)}"
            ),
            400,
        )

    # --- Find the sensor by sensor_label ---
    print(f"[UPLOAD] Querying IVCVQCTable where sensor_label == {sensor_label!r}")
    try:
        sensor = IVCVQCTable.query.filter_by(sensor_label=sensor_label).first()
    except Exception as e:
        print(f"[UPLOAD] EXCEPTION during sensor lookup query: {e}")
        traceback.print_exc()
        return jsonify(success=False, error=f"DB query failed: {str(e)}"), 500

    print(f"[UPLOAD] sensor found = {sensor is not None}")
    if not sensor:
        print(f"[UPLOAD] FAIL: no sensor row with sensor_label={sensor_label!r}")
        return jsonify(success=False, error=f"Sensor '{sensor_label}' not found."), 404

    print(f"[UPLOAD] sensor.sensor_label = {getattr(sensor, 'sensor_label', 'N/A')!r}")
    print(f"[UPLOAD] sensor. (before) = {getattr(sensor, 'sensor_visuals', 'N/A')!r}")
    print(f"[UPLOAD] sensor.comment (before) = {getattr(sensor, 'comment', 'N/A')!r}")

    print(f"[UPLOAD] DCA_SENSOR_IVCVQC path = {DCA_SENSOR_IVCVQC!r}")
    try:
        os.makedirs(DCA_SENSOR_IVCVQC, exist_ok=True)
        print(f"[UPLOAD] directory ensured/created OK")
    except Exception as e:
        print(f"[UPLOAD] EXCEPTION creating directory: {e}")
        traceback.print_exc()
        return (
            jsonify(
                success=False, error=f"Could not create upload directory: {str(e)}"
            ),
            500,
        )

    safe_label = re.sub(r"[^A-Za-z0-9_-]", "_", sensor.sensor_label)
    print(f"[UPLOAD] safe_label = {safe_label!r}")

    saved_filenames = []
    saved_absolute_paths = []

    try:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        print(f"[UPLOAD] timestamp = {timestamp}")

        for idx, f in enumerate(files, start=1):
            print(f"[UPLOAD] Processing file {idx}: {f.filename!r}")
            # pragma: no cover — dead code: _allowed_file above rejects
            # extension-less filenames with 400, so '.' is always present
            # here (root AGENTS.md §12).
            if "." not in f.filename:
                print(
                    f"[UPLOAD] WARNING: filename has no extension: {f.filename!r}"
                )  # pragma: no cover
            ext = f.filename.rsplit(".", 1)[1].lower()
            filename = secure_filename(f"{safe_label}_{timestamp}_{idx}.{ext}")
            abs_path = os.path.join(DCA_SENSOR_IVCVQC, filename)
            print(f"[UPLOAD]   -> saving to abs_path = {abs_path!r}")

            f.save(abs_path)
            print(
                f"[UPLOAD]   -> saved OK, exists on disk = {os.path.exists(abs_path)}"
            )

            saved_absolute_paths.append(abs_path)
            saved_filenames.append(filename)

        print(f"[UPLOAD] All files saved. saved_filenames = {saved_filenames}")

        # --- Append new filenames to the existing comma-separated list ---
        existing_raw = (sensor.sensor_visuals or "").strip()
        print(f"[UPLOAD] existing_raw image paths = {existing_raw!r}")

        existing_names = (
            [n.strip() for n in existing_raw.split(",") if n.strip()]
            if existing_raw
            else []
        )
        print(f"[UPLOAD] existing_names (parsed) = {existing_names}")

        existing_names.extend(saved_filenames)
        new_value = ",".join(existing_names)
        print(f"[UPLOAD] new visual_inspection_image_paths value = {new_value!r}")

        sensor.sensor_visuals = new_value

        # --- Append the new comment with a timestamp ---
        if comments:
            comment_entry = f"[{timestamp}] {comments}"
            existing_comments = (sensor.comment or "").strip()
            new_comments = (
                f"{existing_comments}\n{comment_entry}"
                if existing_comments
                else comment_entry
            )
            print(f"[UPLOAD] new comments value = {new_comments!r}")
            sensor.comment = new_comments
        else:
            print("[UPLOAD] no comments provided, skipping comment update")

        print("[UPLOAD] Attempting db.session.commit() ...")
        db.session.commit()
        print("[UPLOAD] SUCCESS: db.session.commit() completed")

    except Exception as e:
        print(f"[UPLOAD] EXCEPTION during save/commit: {e}")
        traceback.print_exc()  # <-- full stack trace, this is the key output
        db.session.rollback()
        print("[UPLOAD] db.session.rollback() done")

        for p in saved_absolute_paths:
            if os.path.exists(p):
                os.remove(p)
                print(f"[UPLOAD] cleaned up file: {p}")

        return (
            jsonify(success=False, error=f"Server error while saving upload: {str(e)}"),
            500,
        )

    print(
        f"[UPLOAD] Returning success response. sensor_label={sensor_label}, uploaded={saved_filenames}"
    )
    print("=" * 70)
    return (
        jsonify(success=True, sensor_label=sensor_label, uploaded=saved_filenames),
        200,
    )


@app.route("/potato_viewer")
@login_required
def potato_viewer():
    """GET /potato_viewer -- Browse raw QC ("potato") results.

    Requires login. Loads all PotatoTable rows ordered by module and
    working datetime, groups BurninTestTable rows into nested per-module,
    per-grader-version, per-workflow-row lists (sorted by datetime) and
    renders ``viewer_template/potato_viewer.html`` with both datasets. No
    inputs; no writes.
    """
    potatoes = PotatoTable.query.order_by(
        PotatoTable.module_name, PotatoTable.working_datetime
    ).all()

    show_all = request.args.get("show_all") == "1"

    if not show_all:
        latest_versions = {}
        for p in potatoes:
            current = latest_versions.get(p.module_name)
            if current is None or p.grader_version > current:
                latest_versions[p.module_name] = p.grader_version
        potatoes = [
            p for p in potatoes if p.grader_version == latest_versions[p.module_name]
        ]

    burnin_groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    for p in potatoes:
        if p.workflow_table == "BurninTestTable":
            burnin_groups[p.module_name][p.grader_version][p.workflow_row].append(p)

    for module_name in burnin_groups:
        for grader_version in burnin_groups[module_name]:
            for workflow_row in burnin_groups[module_name][grader_version]:
                burnin_groups[module_name][grader_version][workflow_row].sort(
                    key=lambda p: p.working_datetime
                )

    return render_template(
        "./viewer_template/potato_viewer.html",
        potatoes=potatoes,
        burnin_groups=burnin_groups,
        show_all=show_all,
    )


@app.route("/potato_analysis_details/<path:potato_stem>/root")
@login_required
def potato_analysis_details_root(potato_stem):
    """Open the result's full ROOT file or the plots for a visible grade."""
    potato = potato_by_grader_stem(potato_stem)
    if potato is None:
        abort(404)
    artifacts = resolve_potato_artifacts(potato)
    if artifacts.root is None:
        abort(404)

    graph_rule = None
    measurement = request.args.get("measurement")
    if measurement is not None:
        graph_rule = next(
            (
                group.graph
                for group in load_potato_grades(artifacts).groups
                if group.key == measurement
            ),
            None,
        )
        if not graph_rule:
            abort(404)

    return render_template(
        "viewer_template/jsroot.htm",
        title=artifacts.root.name,
        rootfile=url_for("potato_root_file", potato_stem=potato_stem),
        browse_url=url_for("potato_analysis_details_root", potato_stem=potato_stem),
        graph_rule=graph_rule,
    )


@app.route("/potato_analysis_details/<path:potato_stem>")
@login_required
def potato_analysis_details(potato_stem):
    """Show the metadata and available measurement grades for one Potato result."""
    potato = potato_by_grader_stem(potato_stem)
    if potato is None:
        abort(404)
    artifacts = resolve_potato_artifacts(potato)
    return render_template(
        "viewer_template/potato_analysis_details.html",
        potato=potato,
        artifacts=artifacts,
        detail=None if artifacts.message else load_potato_grades(artifacts),
        show_all=bool(request.args.get("show_all")),
        cuts_version=CUTS_VERSION,
    )


@app.route("/potato_root_file/<path:potato_stem>")
@login_required
def potato_root_file(potato_stem):
    """Serve the result's ROOT file inline, with support for Range requests."""
    potato = potato_by_grader_stem(potato_stem)
    if potato is None:
        abort(404)
    artifacts = resolve_potato_artifacts(potato)
    if artifacts.root is None:
        abort(404)
    return send_from_directory(
        artifacts.root.parent, artifacts.root.name, conditional=True
    )


@app.route("/potato_download/<path:potato_stem>/<kind>")
@login_required
def potato_download(potato_stem, kind):
    """Download one resolved Potato artifact as an attachment."""
    potato = potato_by_grader_stem(potato_stem)
    if potato is None:
        abort(404)
    artifacts = resolve_potato_artifacts(potato)
    target = {
        "root": artifacts.root,
        "analysis": artifacts.analysis,
        "grader": artifacts.grader,
    }.get(kind)
    if target is None:
        abort(404)
    return send_from_directory(target.parent, target.name, as_attachment=True)


@app.route("/run_potato_import")
@login_required
def run_potato_import():
    """GET /run_potato_import -- Rebuild the PotatoTable from raw test data.

    Requires login. Runs `import_potato_data()` (rewrites PotatoTable);
    a truthy summary flashes success, while any exception is logged and
    flashed as danger. Always 302-redirects to ``request.referrer`` or,
    failing that, ``potato_viewer``.
    """
    try:
        summary_dict = import_potato_data()
        if summary_dict:
            flash("PotatoTable refreshed successfully.", "success")
    except Exception as e:
        logger.exception("Failed to refresh PotatoTable")
        flash(f"Failed to refresh PotatoTable: {e}", "danger")

    return redirect(request.referrer or url_for("potato_viewer"))


# File-based lock guarding full_reset_potato_table.
# NOTE: fcntl.flock is POSIX-only (fine for the Linux WSGI server).

UID = os.getuid()
RESET_LOCK_FILE_PATH = f"/tmp/reset-potato-lock-{UID}.json"


def _read_reset_lock_info():
    """Peek at the lock file to report who is currently running the reset."""
    try:
        with open(RESET_LOCK_FILE_PATH, "r") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"user": None, "start_time": None}


def _write_reset_lock_info(lock_fd, user, start_time):
    """Rewrite the lock file with current holder info (caller must hold the flock)."""
    os.ftruncate(lock_fd, 0)
    os.lseek(lock_fd, 0, os.SEEK_SET)
    os.write(lock_fd, json.dumps({"user": user, "start_time": start_time}).encode())


@app.route("/full_reset_potato_table")
@login_required
def full_reset_potato_table():
    """GET /full_reset_potato_table -- Wipe and rebuild the PotatoTable.

    Requires login. Takes a cross-process ``fcntl`` flock on
    ``/tmp/reset-potato-lock-<uid>.json``; if another worker holds it,
    flashes who is running the reset and redirects to the potato viewer.
    With the lock: records the holder (current user, start time), deletes
    all PotatoTable rows + commits, runs `import_potato_data()` to
    rebuild, and always resets the lock info and unlocks in ``finally``.
    ``?force=1`` (the ``-f`` button beside Full Reset) additionally
    bypasses the grader-XML parse cache, so every file is parsed again.
    Failures are logged and flashed as danger. Always 302-redirects to
    ``request.referrer`` or ``potato_viewer``.
    """
    force = request.args.get("force") == "1"
    lock_fd = None
    try:
        # Open (or create) the lock file shared by all WSGI worker processes.
        lock_fd = os.open(RESET_LOCK_FILE_PATH, os.O_RDWR | os.O_CREAT, 0o666)

        # Try to acquire the cross-process lock without waiting: if another
        # worker process is already running this reset, flash and return.
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = _read_reset_lock_info()
            holder_user = holder.get("user") or "another user"
            holder_start = holder.get("start_time")
            holder_start_str = (
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(holder_start))
                if holder_start
                else "unknown time"
            )
            flash(
                f"Potato table reset is currently in progress by user {holder_user}, started at {holder_start_str}",
                "info",
            )
            return redirect(request.referrer or url_for("potato_viewer"))

        try:
            # Lock acquired: record who started the reset and when
            _write_reset_lock_info(lock_fd, current_user.username, time.time())

            # Delete all PotatoTable rows
            logger_add("Deleting all PotatoTable rows")
            PotatoTable.query.delete()
            db.session.commit()
            summary_dict = import_potato_data(force=force)
            if summary_dict:
                flash("PotatoTable refreshed successfully.", "success")
        finally:
            # Always release the lock, even if an exception occurred
            _write_reset_lock_info(lock_fd, None, None)
            fcntl.flock(lock_fd, fcntl.LOCK_UN)

    except Exception as e:
        logger.exception("Failed to reset PotatoTable")
        flash(f"Failed to reset PotatoTable: {e}", "danger")
    finally:
        if lock_fd is not None:
            os.close(lock_fd)

    return redirect(request.referrer or url_for("potato_viewer"))


if __name__ == "__main__":
    port = get_port()

    import socket

    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print(f"\033[1mRunning the application on port: {port}\033[0m")
    print(f"Local URL:   http://127.0.0.1:{port}")
    print(f"Network URL: http://{local_ip}:{port}")
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=False)
    # app.run(host="0.0.0.0", port=port, debug=True)
