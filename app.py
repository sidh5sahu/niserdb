from flask import (
    Flask,
    session,
    render_template,
    request,
    jsonify,
    url_for,
    redirect,
    flash,
    send_from_directory,
)
from collections import defaultdict
from flask_migrate import Migrate
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import ForeignKey
from sqlalchemy.orm import aliased, relationship, joinedload
from sqlalchemy import Integer, String, Boolean, DateTime
from flask_login import UserMixin, login_user, LoginManager, current_user, logout_user
import os
import re
from werkzeug.utils import secure_filename
from flask_bootstrap import Bootstrap5
from flask_ckeditor import CKEditor
from flask_login import (
    UserMixin,
    login_user,
    LoginManager,
    login_required,
    current_user,
    logout_user,
)
from sqlalchemy.exc import SQLAlchemyError
import json
import datetime
import sqlite3
import sqlparse
from sqlalchemy import inspect
import csv
import json
from sqlalchemy import func
from routes.resources_endpoints import endpoints_bp
from workflow_viewer import workflow_viewer
from save_form_database import SaveToDataBase
from utilities.calculate_dew_point import calculate_dew_point
from utilities.tools import get_sensor_process_summary, get_module_process_summary, get_station_info_for_viewer

# below  import all the forms required , which is defined in the forms.py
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
    SensorHVTailEncapsulationForm,
    SensorIVTest,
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
    EditEntryForm,
)

# from database_table import User , Station , db
# TO DO: Need to change the import statement to import all the tables from database_table.py
from database_table_workflow_form import (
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
    OtherTable,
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
    BurninTestTable,
)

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
    "Noise Test GIPHT": NoiseTestGiphtTable,
    "Module Final": ModuleFinalTable,
    "Burnin Test": BurninTestTable,
    "Elog": ElogTable,
}

#  create the flask object and follow some rules
app = Flask(__name__)
app.config["SECRET_KEY"] = "secret-key-goes-here_a"
# define the Folder path here

# app.config['UPLOAD_FOLDER'] = "static/uploads"

app.config["UPLOADS"] = "DATABASE/UPLOADS"
os.makedirs(app.config["UPLOADS"], exist_ok=True)
ckeditor = CKEditor(app)
Bootstrap5(app)

db_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), "DATABASE/DB")
app.config["SQLALCHEMY_DATABASE_URI"] = f'sqlite:///{os.path.join(db_dir, "nisers.db")}'
db.init_app(app)
migrate = Migrate(app, db)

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
    "ModuleEncapsulationTable": ModuleEncapsulationTable,
    "ModuleEncapsulationGlueHeightTestTable": ModuleEncapsulationGlueHeightTestTable,
    "NoiseTestGiphtTable": NoiseTestGiphtTable,
    "BurninTestTable": BurninTestTable,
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
    "OtherTable": OtherTable,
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

app.register_blueprint(endpoints_bp)
# Flask log-in  ,this part is crucial for authenticaton

login_manager = LoginManager()
login_manager.init_app(app)


@login_manager.user_loader
def load_user(username):
    return db.get_or_404(UserTable, username)


# upload folder for the images
# Configuration
UPLOAD_FOLDER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "DATABASE", "UPLOADS"
)
ALLOWED_EXTENSIONS = {"txt", "pdf", "png", "jpg", "jpeg", "gif", "csv", "xlsx", "xls"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
# Ensure upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


with app.app_context():
    db.create_all()

@app.context_processor
def inject_port():
    return {'port': request.environ.get('SERVER_PORT')}


@app.route("/")
def home():
    if not current_user.is_authenticated:
        return render_template("index.html")
    else:
        return redirect(url_for("secrets"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        # Query the Users table based on the username
        result = db.session.execute(
            db.select(UserTable).where(UserTable.username == username)
        )  # change niser to username later
        user = result.scalar()
        count_result = db.session.execute(
            db.select(func.count()).select_from(UserTable)
        )
        if user:
            if not user.is_active:
                flash("Your account is inactive. Please contact support.")
                return redirect(url_for("login"))

            # Verify password
            if check_password_hash(user.password, password):
                login_user(user)
                return redirect(url_for("secrets"))
            else:
                flash("Incorrect password, please try again.")
        else:
            flash("User does not exist, please check your email.")

    return render_template("login.html")


@app.route("/secrets")
@login_required
def secrets():
    return render_template("home.html")


@app.route("/workflow_editor")
@login_required
def work_flow():
    return render_template("workflow_editor.html")


@app.route("/workflow_viewer")
def workflow_viewer_route():
    return workflow_viewer()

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
    "others": OtherTable,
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
    "module_carrier": "Module carrier"
}

@app.route("/material-viewer/<category>")
def material_receiver_category_route(category):
    category_lower = category.lower()
    model = material_category_model_mapping.get(category_lower)
    category_display_name = category_display_names.get(category_lower, category_lower.replace("_", " ").capitalize())
    if not model:
        return render_template("error.html", message=f"No data found for category '{category}'")

    entries = (
        db.session.query(model)
        .options(joinedload(model.material_receiver_common))
        .filter_by(valid=True)
        .order_by(model.id.desc())
        .all()
    )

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
    "ground balancer": "ground_balancer_id"
}

    category_id_field = category_id_fields.get(category_lower, f"{category_lower}_id")
    if not category_id_field:
        return render_template("error.html", message=f"Unsupported category field for '{category}'")


    for entry in entries:
        row_data = {
            "id": entry.id,
            "Name": getattr(entry, category_id_field, None),
            "material_receiver_common_id": entry.material_receiver_common_id
        }


        for extra_field in ["sensor_position", "sensor_orientation", "expiry_date"]:
            if hasattr(entry, extra_field):
                row_data[extra_field] = getattr(entry, extra_field)

        material_data.append(row_data)

    return render_template(
        "viewer_template/category_material_viewer.html",
        material_data=material_data,
        category_selected=category_display_name,
        workflow_name="Material Receiver"
    )

@app.route("/jsroot/<folder>/<filename>")
@login_required
def jsroot(folder, filename):
    title = os.path.basename(filename)
    rootfile = f"/{folder}/{filename}"
    jsrootPage = render_template(
        "viewer_template/jsroot.htm", title=title, rootfile=rootfile
    )
    # print(jsrootPage)
    return jsrootPage


# when you click on the modules in the homepage this method is called and modules.html is rendered
@app.route("/download_<folder_name>_file/<filename>")
def download_file(folder_name, filename):
    """
    Generic route to download files from various upload folders.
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
        "pull_test": PULL_TEST_UPLOAD_FOLDER,
        "wire_bonding": WIRE_BONDING_UPLOAD_FOLDER,
        "module_encapsulation": MODULE_ENCAPSULATION_UPLOAD_FOLDER,
    }

    # Get the folder path from the mapping
    folder_path = folder_mapping.get(folder_name)
    if not folder_path:
        return "Invalid folder name", 404

    # Serve the file from the corresponding folder
    return send_from_directory(folder_path, filename, as_attachment=True)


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
NOISE_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/noise_test_resources/"
PULL_TEST_UPLOAD_FOLDER = "DATABASE/UPLOADS/pull_test_resources/"
WIRE_BONDING_UPLOAD_FOLDER = "DATABASE/UPLOADS/wire_bonding_resources"

@app.route("/get_image/<filename>")
def get_image(filename):
    """Serve images from the MATERIAL_UPLOAD_FOLDER."""
    return send_from_directory(MATERIAL_UPLOAD_FOLDER, filename)


@app.route("/modules")
@login_required
def show_module():
    return render_template("modules.html")


@app.route("/sensor_summary_all", endpoint="sensor_summary_all")
@app.route("/sensor_summary/<sensor_name>", endpoint="sensor_summary")
def sensor_summary_viewer(sensor_name=None):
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
    summary = get_sensor_process_summary(sensor_name)
    return jsonify(summary)


@app.route("/module_summary_all", endpoint="module_summary_all")
@app.route("/module_summary/<module_id>", endpoint="module_summary")
def module_summary_viewer(module_id=None):
    conn = sqlite3.connect("DATABASE/DB/nisers.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT DISTINCT module_id FROM SensorGluingTable WHERE module_id IS NOT NULL"
    )
    all_modules = [row[0] for row in cursor.fetchall()]
    conn.close()
    return render_template(
        "viewer_template/module_summary.html",
        all_modules=all_modules,
        preselected=module_id,
    )


@app.route("/api/module_summary/<module_id>")
def api_module_summary(module_id):
    summary = get_module_process_summary(module_id)
    return jsonify(summary)


def get_table_data_dict_with_parent(Model, session):
    # Fetch all rows for the given model
    rows = session.query(Model).all()

    # Introspect model to get columns and relationships
    mapper = inspect(Model)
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
            Model, parent_relationship_name_id[fk]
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


def get_field_values_by_given_ids(Model, list_pks, field_name):
    records = [
        (row.id, getattr(row, field_name))
        for row in Model.query.filter(Model.id.in_(list_pks), Model.valid == True).all()
    ]

    return [("", "")] + records


# TABLES = {'Users': UserTable, "material_receiver" : MaterialReceivingCommonTable}
@app.route('/show_database_table', methods=['GET', 'POST'])
@login_required
def show_database_table():
    directory = app.config['UPLOADS']
    files = os.listdir(directory)
    files = [f for f in files if os.path.isfile(os.path.join(directory, f))]

    # Use query args or form data to get selected table
    selected_table = request.args.get('table_name') or request.form.get('table_name') or 'Users'

    model = TABLES.get(selected_table, ModuleFinalTable)
    columns = [column.name for column in model.__table__.columns]
    rows = model.query.all()

    # Check if inversion requested
    invert = request.args.get('invert', 'true').lower() == 'true'

    parents = get_table_data_dict_with_parent(model, db.session)
    rows_data = [{column: getattr(row, column) for column in columns} for row in rows]
    raw_id = request.args.get('id')

    if raw_id:
        try:
            raw_id = int(raw_id)
            rows_data = [r for r in rows_data if r.get('id') == raw_id]
        except ValueError:
            rows_data = []

    final_rows_data = rows_data[::-1] if invert else rows_data

    return render_template(
        'show_db_table.html',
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

@app.route('/query_db', methods=['GET', 'POST'])
@login_required
def query_db():
    BANNED_KEYWORDS = ['insert', 'update', 'delete', 'drop', 'pragma', 'attach', 'alter', 'create']

    def is_safe_select_query(query: str) -> bool:
        query = query.strip()
        parsed = sqlparse.parse(query)

        if len(parsed) != 1:
            return False  # Only 1 statement allowed

        if parsed[0].get_type() != 'SELECT':
            return False  # Only SELECTs allowed

        lowered = query.lower()
        if any(keyword in lowered for keyword in BANNED_KEYWORDS):
            return False

        return True

    result = None
    columns = []
    error = None
    query = ""

    if request.method == 'POST':
        query = request.form.get('query', '')
        if is_safe_select_query(query):
            try:
                db_path = os.path.join(db_dir, "nisers.db")
                conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute(query)
                result = cursor.fetchall()
                columns = result[0].keys() if result else []
            except Exception as e:
                error = str(e)
        else:
            error = "Unsafe or invalid query. Only SELECT queries are allowed."

    return render_template("query_db.html", result=result, columns=columns, query=query, error=error)


@app.route("/download/<filename>")
def download(filename):
    directory = app.config["UPLOADS"]
    return send_from_directory(directory, filename)


def process_data(data):
    tables = {}
    if not data:
        return tables

    for entry in data:
        category = entry.get("material_type", "Unknown")  # Categorize by material_type
        if category not in tables:
            tables[category] = {"headers": entry.keys(), "rows": []}
        tables[category]["rows"].append(entry)

    return tables


# when you click on a specific module id this method is executed and module_report.html corresponding to that module will# be rendered and it is under ..
@app.route("/module_report")
@login_required
def module_report():
    return render_template("module_report.html")


"""
 this portion is the activated when stations is clicked basically it shows all the stations that are available in the database and gives a options to add more stations
"""


@app.route("/stations")
@login_required
def stations():
    with app.app_context():
        all_stations = get_station_info_for_viewer()
        return render_template(
            "all_stations.html",
            all_stations=all_stations,
            user_name=current_user.username,
        )


"""
This show_form functions adds the new station to the database and redirect to the the method stations page after successfull completion

"""


@app.route("/station_form", methods=["GET", "POST"])
@login_required
def show_form():
    form = AddStationForm()
    if form.validate_on_submit():
        form_data_dict = get_add_station_form_data(form)
        save_station_to_db(form_data_dict)
        return redirect(url_for("stations"))
    return render_template("add_station_form.html", form=form)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))


# this part meant for downloding the report corresponding to a perticular module


@app.route("/download_module_report")
@login_required
def download_module_report():
    return send_from_directory("static", path="files/cheat_sheet.pdf")


"""
 here the main thing comes , in the workflow page when you select a process , the num gets it's value which is defined in the workflow.html have a look , that number will tell(see the logic below)  which form to show and after we have to save the data entered in the form to the database once the form is validated
  Also the visual_inspection.html renders the form
"""


@app.route("/add_data", methods=["GET", "POST"])
@login_required
def add_data():
    workflow_name = request.args.get("workflow_name", "Workflow Editor")

    # Initialize breadcrumbs
    breadcrumbs = [("Home", url_for("home")), ("Workflow Editor", url_for("work_flow"))]

    if workflow_name == "Material Receiver":
        valid_sensor_ids = [
            s.sensor_id
            for s in db.session.query(SensorTable).filter_by(valid=True).all()
        ]
        valid_glue_ids = [
            g.glue_batch_id
            for g in db.session.query(GlueTable).filter_by(valid=True).all()
        ]
        valid_bond_wire_ids = [
            b.spool_id
            for b in db.session.query(BondWireTable).filter_by(valid=True).all()
        ]
        valid_wedge_tool_ids = [
            w.wedge_tool_id
            for w in db.session.query(WireBonderWedgeToolTable)
            .filter_by(valid=True)
            .all()
        ]
        valid_feh_ids = [
            f.feh_id for f in db.session.query(FEHTable).filter_by(valid=True).all()
        ]
        valid_seh_ids = [
            s.seh_id for s in db.session.query(SEHTable).filter_by(valid=True).all()
        ]
        valid_main_bridge_ids = [
            m.main_bridge_id
            for m in db.session.query(MainBridgeTable).filter_by(valid=True).all()
        ]
        valid_stump_bridge_ids = [
            s.stump_bridge_id
            for s in db.session.query(StumpBridgeTable).filter_by(valid=True).all()
        ]
        valid_jig_ids = [
            j.name for j in db.session.query(JigTable).filter_by(valid=True).all()
        ]
        valid_kapton_ids = [
            k.kapton_id
            for k in db.session.query(KaptonStripsTable).filter_by(valid=True).all()
        ]
        valid_vtrx_ids = [
            v.vtrx_id for v in db.session.query(VTRxTable).filter_by(valid=True).all()
        ]
        valid_ground_balancer_ids = [
            g.ground_balancer_id
            for g in db.session.query(GroundBalancerTable).filter_by(valid=True).all()
        ]
        valid_module_carrier_ids = [
            m.module_carrier_id
            for m in db.session.query(ModuleCarrierTable).filter_by(valid=True).all()
        ]

        if request.method == "POST":
            print("all files", request.files)
            filenames_cs = save_multi_request_files(
                request.files, sub_directory="material_receiver_resources"
            )
            form_data_dict = material_receiver_form_dict(request.form, filenames_cs)
            print("form data dict", form_data_dict)
            save_material_receiving_data_to_db(form_data_dict)
            return redirect(url_for("work_flow"))
        else:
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
                select_material="Jig",
                station_names=get_station_info(),
            )
    elif workflow_name == "Visual Inspection":
        return render_template("visual_type.html", breadcrumbs=breadcrumbs)

    elif workflow_name == "Kapton Gluing":
        form = KaptonGluing()
        # check for sensor_pks where valid == True
        sensor_pks = [
            row.id
            for row in db.session.query(SensorTable)
            .filter(SensorTable.valid == True)
            .all()
        ]
        kapton_fks = [
            row.sensor_id
            for row in db.session.query(KaptonGluingTable)
            .filter(KaptonGluingTable.valid == True)
            .all()
        ]
        # print(kapton_fks)
        sensor_pks_selected = [pk for pk in sensor_pks if pk not in kapton_fks]
        # print(sensor_pks_selected)
        form.sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        # print(get_field_values_by_given_ids(SensorTable,sensor_pks_selected, "sensor_id"))
        form.kapton_long_strips.choices = get_field_values_with_id(
            KaptonStripsTable, "kapton_id"
        )
        form.kapton_short_strips.choices = get_field_values_with_id(
            KaptonStripsTable, "kapton_id"
        )
        form.part_A_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.part_B_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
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
        form.cooling_point.choices = [5, 6]
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.station.choices = get_station_info()

        if is_choice_empty(workflow_name, form):
            workflow_name == "Material Receiver"
            return redirect(url_for("add_data", workflow_name="Material Receiver"))

        if form.validate_on_submit():
            data_dict = get_dict_kapton_gluing_form(form)
            print(data_dict)
            save_kapton_gluing_data(data_dict)
            flash("Details saved successfully!")
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Kapton Gluing")
            )
        elif form.view.data:  # If "View" button is clicked
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Kapton Gluing")
            )

    elif workflow_name == "Sensor HV Tail Bonding":
        form = SensorHVTailBondingForm()
        kapton_fks = [
            row.sensor_id
            for row in db.session.query(KaptonGluingTable)
            .filter(KaptonGluingTable.valid == True)
            .all()
        ]
        sensor_hv_tail_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailBondingTable)
            .filter(SensorHVTailBondingTable.valid == True)
            .all()
        ]
        sensor_pks_selected = [pk for pk in kapton_fks if pk not in sensor_hv_tail_fks]
        form.sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.bond_wire_id.choices = get_field_values_with_id(BondWireTable, "spool_id")
        form.wire_bonder_wedge_tool_id.choices = get_field_values_with_id(
            WireBonderWedgeToolTable, "wedge_tool_id"
        )
        form.station_id.choices = get_station_info()
        if is_choice_empty(workflow_name, form):
            workflow_name == "Material Receiver"
            return redirect(url_for("add_data", workflow_name="Material Receiver"))

        if form.validate_on_submit():
            data_dict = get_dict_sensor_hv_tail_bonding_form(form)
            save_sensor_hv_tail_bonding_data(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor HV Tail Bonding")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor HV Tail Bonding")
            )

    elif workflow_name == "Sensor HV Tail Pull Test":
        form = SensorHVTailPullTestForm()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.station_id.choices = get_station_info()
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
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
        elif form.view.data:
            return redirect(
                url_for(
                    "workflow_viewer_route", workflow_name="Sensor HV Tail Pull Test"
                )
            )

    elif workflow_name == "Sensor HV Tail Encapsulation":
        form = SensorHVTailEncapsulationForm()
        sensor_hv_tail_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailBondingTable)
            .filter(SensorHVTailBondingTable.valid == True)
            .all()
        ]
        sensor_hv_tail_encaps_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailEncapsulationTable)
            .filter(SensorHVTailEncapsulationTable.valid == True)
            .all()
        ]
        # print(sensor_hv_tail_fks , sensor_hv_tail_encaps_fks)
        # print(kapton_fks)
        sensor_pks_selected = [
            pk for pk in sensor_hv_tail_fks if pk not in sensor_hv_tail_encaps_fks
        ]
        # print(sensor_pks_selected)
        form.sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.glue_part_A_id.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.glue_part_B_id.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.station_id.choices = get_station_info()
        if form.validate_on_submit():
            data_dict = get_dict_sensor_hv_tail_encapsulation_form(form)
            save_sensor_hv_tail_encapsulation_data(data_dict)
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor HV Tail Encapsulation",
                )
            )
        elif form.view.data:
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor HV Tail Encapsulation",
                )
            )

    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        form = SensorKaptonHVIsolationTest()
        sensor_hv_tail_encaps_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailEncapsulationTable)
            .filter(SensorHVTailEncapsulationTable.valid == True)
            .all()
        ]
        # print(kapton_fks)
        sensor_pks_selected = sensor_hv_tail_encaps_fks
        form.sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        form.station_id.choices = get_station_info()
        # form.sensor_id.choices = [(sensor.sensor_id, sensor.sensor_id) for sensor in sensor_ids]
        if form.validate_on_submit():
            dict_hv_data = get_dict_hv_form(form)
            print(dict_hv_data)
            save_hv_data(dict_hv_data)
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor-Kapton HV Isolation Test",
                )
            )
        elif form.view.data:
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Sensor-Kapton HV Isolation Test",
                )
            )

    elif workflow_name == "Sensor IV Test":
        form = SensorIVTest()
        sensor_hv_tail_encaps_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailEncapsulationTable)
            .filter(SensorHVTailEncapsulationTable.valid == True)
            .all()
        ]
        # print(kapton_fks)
        sensor_pks_selected = sensor_hv_tail_encaps_fks
        form.sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        # form.sensor_id.choices = get_field_values_with_id(SensorHVTailEncapsulationTable, "sensor_id")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            dict_iv_data = get_dict_iv_form(form)
            save_iv_data(dict_iv_data)
            print("iv test data ", dict_iv_data)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor IV Test")
            )

    elif workflow_name == "Sensor Gluing":
        breadcrumbs.append(("Sensor Gluing", "#"))
        sensor_hv_tail_encaps_fks = [
            row.sensor_id
            for row in db.session.query(SensorHVTailEncapsulationTable)
            .filter(SensorHVTailEncapsulationTable.valid == True)
            .all()
        ]
        sensor_top_gluing_fks = [
            row.top_sensor_id
            for row in db.session.query(SensorGluingTable)
            .filter(SensorGluingTable.valid == True)
            .all()
        ]
        sensor_bottom_gluing_fks = [
            row.bottom_sensor_id
            for row in db.session.query(SensorGluingTable)
            .filter(SensorGluingTable.valid == True)
            .all()
        ]
        # TODO: seperate top and bottom sensors
        sensor_gluing_fks = sensor_top_gluing_fks + sensor_bottom_gluing_fks
        sensor_pks_selected = [
            pk for pk in sensor_hv_tail_encaps_fks if pk not in sensor_gluing_fks
        ]
        form = SensorGluing()
        form.part_A_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.part_B_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.top_sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        form.bottom_sensor_id.choices = get_field_values_by_given_ids(
            SensorTable, sensor_pks_selected, "sensor_id"
        )
        form.main_bridge_L_id.choices = get_field_values_with_id(
            MainBridgeTable, "main_bridge_id"
        )
        form.main_bridge_R_id.choices = get_field_values_with_id(
            MainBridgeTable, "main_bridge_id"
        )
        form.stump_bridge_seh_id.choices = get_field_values_with_id(
            StumpBridgeTable, "stump_bridge_id"
        )
        # also add null value in below choice
        form.stump_bridge_gb_id.choices = [(0, None)] + get_field_values_with_id(
            StumpBridgeTable, "stump_bridge_id"
        )
        form.station_id.choices = get_station_info()
        if form.validate_on_submit():
            dict_sensor_gluing_data = get_dict_sensor_gluing_form(form)

            if dict_sensor_gluing_data: # i.e dict_sensor_gluing_data is not empty
                save_sens_gluing(dict_sensor_gluing_data)
                # SaveToDataBase().save_sensor_gluing_form(form, db, app.config['UPLOADS'])
                return redirect(
                    url_for("workflow_viewer_route", workflow_name="Sensor Gluing")
                )
            else:
                flash("Some error occured, kindly re-check the form", "danger")
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Sensor Gluing")
            )

    elif workflow_name == "Needle Metrology":
        form = NeedleMetrologyForm()
        form.module_id.choices = get_field_values_with_id(
            SensorGluingTable, "module_id"
        )
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.station_id.choices = get_station_info()
        # form.module_id.choices = [(module.module_id, module.module_id) for module in module_ids]
        if form.validate_on_submit():
            data_needle_form = get_dict_needle_metrology(form)
            print(data_needle_form)
            save_needle_data(data_needle_form)
            # SaveToDataBase().save_needle_metrology_form( form, db, app.config['UPLOADS'])
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Needle Metrology")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Needle Metrology")
            )

    elif workflow_name == "Skeleton Preparation":
        form = SkeletonForm()
        feh_choices = get_field_values_with_id(FEHTable, "feh_id")
        feh_L_already_attached = get_field_array_with_foreign_id(
            SkeletonTable, "feh_L_id", "feh_id"
        )
        form.feh_L_id.choices = [("", "---")] + [
            (x, y)
            for x, y in feh_choices
            if "FEH18L" in y and y not in feh_L_already_attached
        ]
        feh_R_already_attached = get_field_array_with_foreign_id(
            SkeletonTable, "feh_R_id", "feh_id"
        )
        form.feh_R_id.choices = [("", "---")] + [
            (x, y)
            for x, y in feh_choices
            if "FEH18R" in y and y not in feh_R_already_attached
        ]

        seh_choices = get_field_values_with_id(SEHTable, "seh_id")
        seh_already_attached = get_field_array_with_foreign_id(
            SkeletonTable, "seh_id", "seh_id"
        )
        form.seh_id.choices = [
            (x, y) for x, y in seh_choices if y not in seh_already_attached
        ]

        vtrx_choices = get_field_values_with_id(VTRxTable, "vtrx_id")
        vtrx_already_attached = get_field_array_with_foreign_id(
            SkeletonTable, "vtrx_id", "vtrx_id"
        )
        form.vtrx_id.choices = [
            (x, y) for x, y in vtrx_choices if y not in vtrx_already_attached
        ]

        ground_balancer_choices = get_field_values_with_id(
            GroundBalancerTable, "ground_balancer_id"
        )
        ground_balancer_already_attached = get_field_array_with_foreign_id(
            SkeletonTable, "ground_balancer_id", "ground_balancer_id"
        )
        form.ground_balancer_id.choices = [
            (x, y)
            for x, y in ground_balancer_choices
            if y not in ground_balancer_already_attached
        ]

        form.carrier_id.choices = get_field_values_with_id(JigTable, "name")
        form.bending_tool_seh_id.choices = get_field_values_with_id(JigTable, "name")
        form.bending_tool_gb_id.choices = get_field_values_with_id(JigTable, "name")
        if form.validate_on_submit():
            skeleton_dict = get_skeleton_form_data(form)
            print(skeleton_dict)
            save_skeleton_data(skeleton_dict)
            # SaveToDataBase().save_skeleton_test_form( form, db, app.config['UPLOADS'])
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Preparation")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Preparation")
            )

    elif workflow_name == "Skeleton Test":
        skeleton_skeleton_pks = [
            row.id
            for row in db.session.query(SkeletonTable)
            .filter(SkeletonTable.valid == True)
            .all()
        ]
        skeleton_hybrid_pks = [
            row.skeleton_id
            for row in db.session.query(HybridGluingTable)
            .filter(HybridGluingTable.valid == True)
            .all()
        ]
        selected_skeleton_pks = [
            pk for pk in skeleton_skeleton_pks if pk not in skeleton_hybrid_pks
        ]
        form = SkeletonTestForm()
        form.skeleton_id.choices = get_field_values_by_given_ids(
            SkeletonTable, selected_skeleton_pks, "skeleton_id"
        )
        form.station_id.choices = get_station_info()
        if form.validate_on_submit():
            skeleton_test_dict = get_skeleton_test_form_data(form)
            print(skeleton_test_dict)
            save_skeleton_test_data(skeleton_test_dict)
            # SaveToDataBase().save_skeleton_test_form( form, db, app.config['UPLOADS'])
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Test")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Skeleton Test")
            )

    elif workflow_name == "Hybrid Gluing":
        module_sensor_gluing_pks = [
            row.id
            for row in db.session.query(SensorGluingTable)
            .filter(SensorGluingTable.valid == True)
            .all()
        ]
        module_hybrid_gluing_fks = [
            row.sensor_gluing_id
            for row in db.session.query(HybridGluingTable)
            .filter(HybridGluingTable.valid == True)
            .all()
        ]
        selected_module_ids = [
            pk for pk in module_sensor_gluing_pks if pk not in module_hybrid_gluing_fks
        ]

        form = HybridGluingForm()
        form.module_id.choices = get_field_values_by_given_ids(
            SensorGluingTable, selected_module_ids, "module_id"
        )
        form.skeleton_id.choices = get_field_values_with_id(
            SkeletonTable, "skeleton_id"
        )
        form.part_A_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.part_B_batch_no.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.station_id.choices = get_station_info()
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.module_carrier_id.choices = get_field_values_with_id(
            ModuleCarrierTable, "module_carrier_id"
        )
        if form.validate_on_submit():
            hybrid_data_dict = get_hybrid_gluing_form_data(form)
            print(hybrid_data_dict)
            save_hybrid_gluing_data(hybrid_data_dict)
            # SaveToDataBase().save_hybrid_gluing_form( form ,db ,app.config['UPLOADS'])
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Hybrid Gluing")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Hybrid Gluing")
            )

    elif workflow_name == "Module Encapsulation":
        module_wire_bond_fks = [
            row.hybrid_gluing_id
            for row in db.session.query(WireBondingTable)
            .filter(WireBondingTable.valid == True)
            .all()
        ]
        module_module_encaps_fks = [
            row.hybrid_gluing_id
            for row in db.session.query(ModuleEncapsulationTable)
            .filter(ModuleEncapsulationTable.valid == True)
            .all()
        ]
        selected_module_keys = [
            pk for pk in module_wire_bond_fks if pk not in module_module_encaps_fks
        ]
        form = ModuleEncapsulationForm()
        form.hybrid_gluing_id.choices = get_field_values_by_given_ids(
            HybridGluingTable, selected_module_keys, "module_id"
        )
        form.glue_part_A_id.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.glue_part_B_id.choices = get_field_values_with_id(
            GlueTable, "glue_batch_id"
        )
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.station_id.choices = get_station_info()
        form.encapsulation_side.choices = ["Top", "Bottom"]
        if form.validate_on_submit():
            module_encapsulation_data_dict = get_module_encapsulation_form_data(form)
            save_module_encapsulation_data(module_encapsulation_data_dict)
            print(module_encapsulation_data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Module Encapsulation")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Module Encapsulation")
            )

    elif workflow_name == "Module Encapsulation Glue Height Test":
        form = ModuleEncapsulationGlueHeightTestForm()
        module_encapsulation_id = get_field_values_with_foreign_id(
            ModuleEncapsulationTable, "hybrid_gluing_id", "module_id"
        )
        module_encapsulation_side = get_field_values_with_id(
            ModuleEncapsulationTable, "encapsulation_side"
        )
        form.module_encapsulation_id.choices = [
            x
            for x, y in zip(module_encapsulation_id, module_encapsulation_side)
            if y[1] == "Bottom"
        ]
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.test_side.choices = ["Bottom"]
        form.test_result.choices = [(0, "Fail"), (1, "Pass")]
        if form.validate_on_submit():
            print(form.test_result.data)
            module_encapsulation_glue_height_test_data_dict = (
                get_module_encapsulation_glue_height_test_form_data(form)
            )
            print(module_encapsulation_glue_height_test_data_dict)
            save_module_encapsulation_glue_height_test_data(
                module_encapsulation_glue_height_test_data_dict
            )
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Module Encapsulation Glue Height Test",
                )
            )
        elif form.view.data:
            return redirect(
                url_for(
                    "workflow_viewer_route",
                    workflow_name="Module Encapsulation Glue Height Test",
                )
            )

    elif workflow_name == "Pull Test":
        module_hybrid_gluing_pks = [
            row.id
            for row in db.session.query(HybridGluingTable)
            .filter(HybridGluingTable.valid == True)
            .all()
        ]
        module_module_encaps_fks = [
            row.hybrid_gluing_id
            for row in db.session.query(ModuleEncapsulationTable)
            .filter(ModuleEncapsulationTable.valid == True)
            .all()
        ]
        selected_module_keys = [
            pk for pk in module_hybrid_gluing_pks if pk not in module_module_encaps_fks
        ]
        form = PullTestForm()
        form.hybrid_gluing_id.choices = get_field_values_by_given_ids(
            HybridGluingTable, selected_module_keys, "module_id"
        )
        form.station_id.choices = get_station_info()
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.quadrant.choices = ["Bottom Left", "Bottom Right", "Top Left", "Top Right"]
        if form.validate_on_submit():
            pull_test_data_dict = get_pull_test_form_data(form)
            save_pull_test_data(pull_test_data_dict)
            print(pull_test_data_dict)
            return redirect(url_for("workflow_viewer_route", workflow_name="Pull Test"))
        elif form.view.data:
            return redirect(url_for("workflow_viewer_route", workflow_name="Pull Test"))

    elif workflow_name == "Wire Bonding":
        module_hybrid_gluing_pks = [
            row.id
            for row in db.session.query(HybridGluingTable)
            .filter(HybridGluingTable.valid == True)
            .all()
        ]
        module_module_encaps_fks = [
            row.hybrid_gluing_id
            for row in db.session.query(ModuleEncapsulationTable)
            .filter(ModuleEncapsulationTable.valid == True)
            .all()
        ]
        selected_module_keys = [
            pk for pk in module_hybrid_gluing_pks if pk not in module_module_encaps_fks
        ]
        form = WireBondingForm()
        form.hybrid_gluing_id.choices = get_field_values_by_given_ids(
            HybridGluingTable, selected_module_keys, "module_id"
        )
        form.station_id.choices = get_station_info()
        form.top_jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.bottom_jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.bond_wire_id.choices = get_field_values_with_id(BondWireTable, "spool_id")
        form.wire_bonder_wedge_tool_id.choices = get_field_values_with_id(
            WireBonderWedgeToolTable, "wedge_tool_id"
        )
        if form.validate_on_submit():
            data_dict = wire_bonding_form_dict(form)
            save_wire_bonding_data(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Wire Bonding")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Wire Bonding")
            )

    elif workflow_name == "Noise Test Gipht":
        form = NoiseTestGiphtForm()
        form.hybrid_gluing_id.choices = get_field_values_with_id(
            HybridGluingTable, "module_id"
        )
        form.station_id.choices = get_station_info()
        form.run_type.choices = ["mod_bonded", "mod_final"]
        if form.validate_on_submit():
            data_dict = get_noise_test_Gipht_form_data(form)
            save_noise_Gipht_data(data_dict)
            print(data_dict)
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Noise Test GIPHT")
            )
        elif form.view.data:
            return redirect(
                url_for("workflow_viewer_route", workflow_name="Noise Test GIPHT")
            )

    elif workflow_name == "Module Final":
        form = ModuleFinalForm()
        form.hybrid_gluing_id.choices = get_field_values_with_id(
            HybridGluingTable, "module_id"
        )  # this give module_id, module_name
        if form.validate_on_submit():
            data_dict = get_module_final_form_data(form)
            print(data_dict)
            save_module_final_data(data_dict)
            return redirect(url_for("show_database_table"))
        elif form.view.data:
            return redirect(url_for("show_database_table"))

    elif workflow_name == "Burnin Test":
        if request.method == "POST":
            data_dict = burnin_form_dict(request.form)
            save_burnin_test_data(data_dict)
            print(data_dict)
            return redirect(url_for("work_flow"))
        return render_template(
            "BurninTest.html",
            module_ids=get_field_values_with_id(HybridGluingTable, "module_id"),
            station_names=get_station_info(),
        )
    return render_template(
        "visual_inspection.html",
        form=form,
        process_name=workflow_name,
        breadcrumbs=breadcrumbs,
    )


def get_dict_form_visual(form, filenames_cs, material_type):
    return {
        "material_type": material_type,
        "material_id": int(form.material_id.data),
        "station": int(form.station.data),
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "files": filenames_cs,
        "comment": form.comment.data,
    }


# < ---------------------- Visual Inspection Part ------------------------------
@app.route("/visual_inspection_data", methods=["GET", "POST"])
@login_required
def visual_inspection_data():
    material_type = request.args.get("material_type")
    material_list = FORM_MAPPING_VISUAL_INSPECTION[material_type]
    visual_material_form = material_list[0]()
    visual_material_form.station.choices = get_station_info()
    visual_material_form.material_id.choices = get_field_values_with_id(
        material_list[2], material_list[1]
    )
    if visual_material_form.validate_on_submit():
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


def get_station_info():
    stations = db.session.query(StationTable.id, StationTable.station_name).all()
    formatted_stations = [
        (station_id, station_name) for station_id, station_name in stations
    ]
    return [("", "---")] + formatted_stations


def get_field_values_with_constraint(model, field_name, constraint):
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

        return [("", "---")] + [tuple(record) for record in query_results]

    except Exception as e:
        raise ValueError(f"Error retrieving data: {e}")


def get_field_values_with_id(model, *field_names):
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

        return [("", "---")] + [tuple(record) for record in query_results]

    except AttributeError as e:
        raise ValueError(f"One or more fields do not exist in {model.__name__}: {e}")


def get_field_values_with_foreign_id(model, field_name, foreign_table_field_name):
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

        return [("", "---")] + [tuple(record) for record in query_results]

    except AttributeError as e:
        raise ValueError(f"Error accessing attributes: {e}")


def get_field_array_with_foreign_id(model, field_name, foreign_table_field_name):
    field_values = get_field_values_with_foreign_id(
        model, field_name, foreign_table_field_name
    )
    return [y for _, y in field_values[1:]]


def is_choice_empty(workflow_name: str, form: object) -> bool:
    workflows_choices = {
        "Visual Inspection": [
            "sensor_id",
            "feh_id",
            "seh_id",
            "main_bridge_id",
            "stump_bridge_id",
        ],
        "Kapton Gluing": [
            "sensor_id",
            "part_A_batch_no",
            "part_B_batch_no",
            "jig_id",
            "station",
        ],
        "Sensor HV Tail Bonding": [
            "sensor_id",
            "jig_id",
            "bond_wire_id",
            "wire_bonder_wedge_tool_id",
            "station",
        ],
        "Sensor HV Tail Pull Test": ["module_id", "station", "jig"],
        "Sensor HV Tail Encapsulation": [
            "sensor_id",
            "jig_id",
            "glue_part_A_id",
            "glue_part_B_id",
            "station",
        ],
        "Sensor-Kapton HV Isolation Test": ["sensor_id", "station"],
        "Sensor IV Test": ["sensor_id", "station"],
        "Sensor Gluing": [
            "part_A_batch_no",
            "part_B_batch_no",
            "jig_id",
            "top_sensor_id",
            "bottom_sensor_id",
            "main_bridge_id",
            "stump_bridge_id",
            "station",
        ],
        "Needle Metrology": ["module_id", "station"],
        "Skeleton Test": [
            "FEH_L",
            "FEH_R",
            "SEH",
            "VTRx",
            "ground_balancer_id",
            "station",
        ],
        "Hybrid Gluing": [
            "module_id",
            "skeleton_id",
            "part_A_batch_no",
            "part_B_batch_no",
            "station",
        ],
        "Module Encapsulation": ["module_id", "glue_a", "glue_b", "jig", "station"],
        "Wire Bonding": ["module_ids", "station_names"],
        "Noise Test Gipht": ["module_id", "station"],
        "Burnin Test": ["module_ids", "station_names"],
    }
    required_fields = workflows_choices.get(workflow_name)

    if required_fields is None:
        return True

    if isinstance(required_fields, dict):
        for field in required_fields:
            if hasattr(form, field) and getattr(form, field).choices == []:
                return True

    if isinstance(required_fields, list):
        for field in required_fields:
            if hasattr(form, field) and getattr(form, field).choices == []:
                return True

    return False


def save_single_file(file, sub_directory):
    if file.filename == "":
        return None
    print(f"File name: {file}")
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    file.filename = secure_filename(file.filename)
    filename_parts = file.filename.rsplit(".", 1)

    if len(filename_parts) == 2:
        original_filename, filename_extension = filename_parts
        filename = f"{original_filename}_{time_stamp}.{filename_extension}"
    else:
        filename = f"{file.filename}_{time_stamp}"

    try:
        os.makedirs(os.path.join(app.config["UPLOADS"], sub_directory), exist_ok=True)
        file_path = os.path.join(app.config["UPLOADS"], sub_directory, filename)
        file.save(file_path)
        return filename
    except:
        print("Failed to save the file")
        return None


def save_multi_files(files, sub_directory):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(app.config["UPLOADS"], sub_directory), exist_ok=True)
        for file in files:
            if file.filename:
                file.filename = secure_filename(file.filename)
                filename_parts = file.filename.rsplit(".", 1)
                if len(filename_parts) == 2:
                    original_filename, filename_extension = filename_parts
                    filename = f"{original_filename}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                else:
                    filename = f"{file.filename}_{time_stamp}_{len(filenames)+1}"
                file_path = os.path.join(app.config["UPLOADS"], sub_directory, filename)
                file.save(file_path)
                filenames.append(filename)

        filename_cs = ",".join(filenames) if filenames else None
        # print(f"comma separated filenames: {filename_cs}")
        return filename_cs

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None


def save_multi_request_files(request_files, sub_directory):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(app.config["UPLOADS"], sub_directory), exist_ok=True)
        # request_file is werkzeug.datastructures.structures.ImmutableMultiDict
        for key in request_files:
            files = request_files.getlist(key)
            print(f"key: {key}, files: {files}")

            for file in files:
                if file.filename:
                    file.filename = secure_filename(file.filename)
                    filename_parts = file.filename.rsplit(".", 1)
                    if len(filename_parts) == 2:
                        original_filename, filename_extension = filename_parts
                        filename = f"{original_filename}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                    else:
                        filename = f"{file.filename}_{time_stamp}_{len(filenames)+1}"
                    file_path = os.path.join(
                        app.config["UPLOADS"], sub_directory, filename
                    )
                    file.save(file_path)
                    filenames.append(filename)

        return ",".join(filenames) if filenames else None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None


def get_add_station_form_data(form):
    return {
        "station_name": form.station_name.data,
        "files": save_single_file(
            form.station_img.data, sub_directory="station_resources"
        ),  # Station Image upload
        "comment": form.station_remarks.data,
        "working_datetime": (
            form.station_created_at.data.strftime("%Y-%m-%dT%H:%M")
            if form.station_created_at.data
            else None
        ),
        "station_location": form.station_location.data,
    }


def material_receiver_form_dict(form, filenames_cs):
    materials = {"material_type": None, "common_data": None, "material_data": None}
    materials["common_data"] = {
        "received_from": form.get("received_from", "Unknown"),
        "po_number": form.get("po_number", "Unknown"),
        "date": form.get("date", "Unknown"),
        "temperature": form.get("temperature", "Unknown"),
        "humidity": form.get("humidity", "Unknown"),
        "dew_point": calculate_dew_point(
            form.get("temperature", "Unknown"), form.get("humidity", "Unknown")
        ),
        "station_id": int(form.get("station_name", "Unknown")),
        "material_comment": form.get("material_comment", ""),
        "img_url": None,
        "files": filenames_cs,
    }
    material_data = {
        "Sensor": None,
        "FEH": None,
        "SEH": None,
        "Main Bridge": None,
        "Stump Bridge": None,
        "Glue": None,
        "Kapton Strips": None,
        "Optical Fibre": None,
        "Bond Wire": None,
        "Other": [],
    }
    materials["material_type"] = form.getlist("material_type[]")[0]
    if form.getlist("material_type[]")[0] == "Glue":
        materials["material_data"] = {
            "material_ids": form.getlist("material_id[]"),
            "expiry_dates": form.getlist("expiry_date[]"),
        }
    elif form.getlist("material_type[]")[0] == "Bond Wire":
        materials["material_data"] = {
            "material_ids": form.getlist("material_id[]"),
            "expiry_dates": form.getlist("expiry_date[]"),
            "spool_numbers": form.getlist("spool_number[]"),
            "wedge_tool_numbers": form.getlist("wedge_tool_no[]"),
        }
    else:
        materials["material_data"] = {"material_ids": form.getlist("material_id[]")}
    return materials


def get_dict_kapton_gluing_form(form):
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="kapton_gluing_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "sensor_position": form.sensor_position.data,
        "sensor_orientation": form.sensor_orientation.data,
        "cooling_point": int(form.cooling_point.data),
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "kapton_long_strips": form.kapton_long_strips.data,
        "kapton_short_strips": form.kapton_short_strips.data,
        "jig_id": form.jig_id.data,
        "station_id": int(form.station.data),
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_dict_sensor_hv_tail_bonding_form(form):
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="sensor_hv_tail_bonding_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "bond_wire_id": form.bond_wire_id.data,
        "wire_bonder_wedge_tool_id": form.wire_bonder_wedge_tool_id.data,
        "station_id": form.station_id.data,
        "comment": form.comment.data,
        "files": filenames_cs,
    }


def get_dict_sensor_hv_tail_encapsulation_form(form):
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="sensor_hv_tail_encapsulation_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "glue_part_A_id": form.glue_part_A_id.data,
        "glue_part_B_id": form.glue_part_B_id.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": form.station_id.data,
        "comment": form.comment.data,
        "files": filenames_cs,
    }


def get_dict_hv_form(form):
    hv_csv_filename = save_single_file(
        form.hv_csv.data, sub_directory="hv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="hv_form_resources")
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "station_id": int(form.station_id.data),
        "hv_csv": hv_csv_filename,  # CSV file upload
        "files": filenames_cs,  # Optional image upload
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_iv_form(form):
    iv_csv_filename = save_single_file(
        form.iv_csv.data, sub_directory="iv_form_resources"
    )
    filenames_cs = save_multi_files(form.files.data, sub_directory="iv_form_resources")
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": form.working_datetime.data.strftime("%Y-%m-%dT%H:%M"),
        "sensor_id": form.sensor_id.data,
        "station_id": int(form.station.data),
        "iv_csv": iv_csv_filename,  # CSV file upload
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_sensor_gluing_form(form):
    module_id = form.module_id.data

    is_valid_module_id = bool(re.match(r"^2S_18_[56]_NIS-1\d{4}$", module_id))
    if not is_valid_module_id:
        form.module_id.errors.append(f"Invalid id format. It should be of type 2S_18_C_NIS-1XXXX. While currently id is {module_id}. C is 5 or 6")
        return None

    filenames_cs = save_multi_files(
        form.multi_file.data, sub_directory="sensor_gluing_resources"
    )
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": module_id,
        "top_sensor_id": form.top_sensor_id.data,
        "bottom_sensor_id": form.bottom_sensor_id.data,
        "main_bridge_L_id": form.main_bridge_L_id.data,
        "main_bridge_R_id": form.main_bridge_R_id.data,
        "stump_bridge_seh_id": form.stump_bridge_seh_id.data,
        "stump_bridge_gb_id": form.stump_bridge_gb_id.data,
        "module_spacing": form.module_spacing.data,
        "cooling_point": int(form.cooling_point.data),
        "jig_id": form.jig_id.data,
        "station_id": int(form.station_id.data),
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict


def get_dict_needle_metrology(form):
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": form.module_id.data,
        "station_id": int(form.station_id.data),
        "jig_id": form.jig_id.data,
        "delta_x": form.delta_x.data,
        "delta_y": form.delta_y.data,
        "rotation": form.rotation.data,
        "top_csv_file": save_single_file(
            form.top_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "bottom_csv_file": save_single_file(
            form.bottom_csv_file.data, sub_directory="needle_metrology_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="needle_metrology_resources"
        ),
        "comment": form.comment.data,
    }
    return data_dict


def get_skeleton_form_data(form):
    skeleton_id = (
        "GB"
        + dict(form.ground_balancer_id.choices)[int(form.ground_balancer_id.data)][-3:]
        + "_FEHR"
        + dict(form.feh_R_id.choices)[int(form.feh_R_id.data)][-3:]
        + "_FEHL"
        + dict(form.feh_L_id.choices)[int(form.feh_L_id.data)][-3:]
    )
    # print(skeleton_id)
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "skeleton_id": skeleton_id,
        "feh_L_id": form.feh_L_id.data,
        "feh_R_id": form.feh_R_id.data,
        "seh_id": form.seh_id.data,
        "vtrx_id": form.vtrx_id.data,
        "ground_balancer_id": form.ground_balancer_id.data,
        "carrier_id": form.carrier_id.data,
        "bending_tool_seh_id": form.bending_tool_seh_id.data,
        "bending_tool_gb_id": form.bending_tool_gb_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="skeleton_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_skeleton_test_form_data(form):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "skeleton_id": form.skeleton_id.data,
        "station_id": int(form.station_id.data),
        "gipht_version": form.gipht_version.data,
        "arduino_yml_file": save_single_file(
            form.arduino_yml_file.data, sub_directory="skeleton_test_resources"
        ),
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="skeleton_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="skeleton_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="skeleton_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_hybrid_gluing_form_data(form):
    filenames_cs = save_multi_files(
        form.files.data, sub_directory="hybrid_gluing_resources"
    )
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_id": dict(form.module_id.choices)[int(form.module_id.data)],
        "sensor_gluing_id": form.module_id.data,
        "skeleton_id": form.skeleton_id.data,
        "module_carrier_id": form.module_carrier_id.data,
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": int(form.station_id.data),
        "jig_id": form.jig_id.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_module_encapsulation_form_data(form):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "glue_part_A_id": form.glue_part_A_id.data,
        "glue_part_B_id": form.glue_part_B_id.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "encapsulation_side": form.encapsulation_side.data,
        "jig_id": form.jig_id.data,
        "station_id": form.station_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_encapsulation_resources"
        ),
        "comment": form.comment.data,
    }


def get_module_encapsulation_glue_height_test_form_data(form):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_encapsulation_id": form.module_encapsulation_id.data,
        "test_side": form.test_side.data,
        "test_result": bool(form.test_result.data),
        "jig_id": form.jig_id.data,
        "files": save_multi_files(
            form.files.data,
            sub_directory="module_encapsulation_glue_height_test_resources",
        ),
        "comment": form.comment.data,
    }


def get_pull_test_form_data(form):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": form.station_id.data,
        "jig_id": form.jig_id.data,
        "quadrant": form.quadrant.data,
        "excel_file": save_single_file(
            form.excel_file.data, sub_directory="pull_test_resources"
        ),
        "files": save_multi_files(form.files.data, sub_directory="pull_test_resources"),
        "comment": form.comment.data,
    }


def get_sensor_hv_tail_pull_test_form_data(form):
    filenames_cs = save_multi_files(
        form.multi_file.data, sub_directory="sensor_hv_tail_pull_test_resources"
    )
    excel_file = save_single_file(
        form.excel_file.data, sub_directory="sensor_hv_tail_pull_test_resources"
    )

    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "sensor_id": form.sensor_id.data,
        "station_id": form.station_id.data,
        "jig_id": form.jig_id.data,
        "excel_file": excel_file,
        "files": filenames_cs,
        "comment": form.comment.data,
    }


def get_noise_test_Gipht_form_data(form):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": calculate_dew_point(form.temp.data, form.humidity.data),
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": int(form.station_id.data),
        "gipht_version": form.gipht_version.data,
        "run_type": form.run_type.data,
        "arduino_yml_file": save_single_file(
            form.arduino_yml_file.data, sub_directory="noise_test_resources"
        ),
        "lv_yml_file": save_single_file(
            form.lv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "hv_yml_file": save_single_file(
            form.hv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "iv_yml_file": save_single_file(
            form.iv_yml_file.data, sub_directory="noise_test_resources"
        ),
        "root_file": save_single_file(
            form.root_file.data, sub_directory="noise_test_resources"
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="noise_test_resources"
        ),
        "comment": form.comment.data,
    }


def get_module_final_form_data(form):
    module_name = dict(form.hybrid_gluing_id.choices)[int(form.hybrid_gluing_id.data)]
    return {
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "module_name": module_name,
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "files": save_multi_files(
            form.files.data, sub_directory="module_final_resources"
        ),
        "comment": form.comment.data,
    }


def wire_bonding_form_dict(form):
    return {
        "hybrid_gluing_id": form.hybrid_gluing_id.data,
        "station_id": form.station_id.data,
        "temperature": form.temperature.data,
        "dewpoint": calculate_dew_point(form.temperature.data, form.humidity.data),
        "humidity": form.humidity.data,
        "working_datetime": (
            form.working_datetime.data.strftime("%Y-%m-%dT%H:%M")
            if form.working_datetime.data
            else None
        ),
        "files": save_multi_files(
            form.files.data, sub_directory="wire_bonding_resources"
        ),
        "top_jig_id": form.top_jig_id.data,
        "bottom_jig_id": form.bottom_jig_id.data,
        "wire_bonder_wedge_tool_id": form.wire_bonder_wedge_tool_id.data,
        "bond_wire_id": form.bond_wire_id.data,
        "comment": form.comment.data,
    }


def burnin_form_dict(form):
    data_dict = {
        "temperature": form.get("temperature"),
        "humidity": form.get("humidity"),
        "dewPoint": form.get("dewPoint"),
        "workingDate": form.get("workingDate"),
        "station_name": form.get("station_id"),
        "module_id": form.getlist("module_id_left[]")
        + form.getlist("module_id_right[]"),
        "comment": form.get("comments"),
        "tracker_root_file": None,
        "tracker_monitor_root_file": None,
        "press_supply_root_file": None,
        "burnnin_box_root_file": None,
    }

    if "Tracker ROOT File" in request.files:
        tracker_root = request.files["Tracker ROOT File"]
        if tracker_root:
            data_dict["tracker_root_file"] = save_multi_request_files(
                tracker_root, sub_directory="burnin_test_resources"
            )

    if "Tracker Monitor ROOT File" in request.files:
        tracker_monitor_file = request.files["Tracker Monitor ROOT File"]
        if tracker_monitor_file:
            data_dict["tracker_monitor_root_file"] = save_multi_request_files(
                tracker_monitor_file, sub_directory="burnin_test_resources"
            )
    if "Press Supply ROOT File" in request.files:
        press_supply_file = request.files["Press Supply ROOT File"]
        if press_supply_file:
            data_dict["press_supply_root_file"] = save_multi_request_files(
                press_supply_file, sub_directory="burnin_test_resources"
            )

    if "Press Supply ROOT File" in request.files:
        burnin_box_file = request.files["Press Supply ROOT File"]
        if burnin_box_file:
            data_dict["burnnin_box_root_file"] = save_multi_request_files(
                burnin_box_file, sub_directory="burnin_test_resources"
            )

    return data_dict


def save_datetime_to_db(working_datetime):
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
        db.session.commit()
        return new_record.id
    except Exception as e:
        db.session.rollback()
        raise e


def save_temp_humi_dew_to_db(temp_humi_dew_data: dict):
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


def get_current_user_id():
    if current_user.is_authenticated:
        return current_user.id
    else:
        return None  # Or raise an exception if preferred


def save_elog_to_db(
    date_time_id, user_id, action, table_name, table_rows, remarks_material_receiver=""
):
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
        db.session.commit()
        return elog_record.id
    except Exception as e:
        db.session.rollback()
        raise e


def save_visual_data_to_db(form_dict, material_list):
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
    print(visual_data["temp_humi_dew_id"])
    print(save_datetime_to_db(form_dict.get("working_datetime")))
    valid_fields = {column.name for column in material_list[3].__table__.columns}
    print(valid_fields)
    if material_list[1] not in valid_fields:
        raise ValueError(
            f"Invalid field name '{material_list[1]}' for table {material_list[3].__name__}"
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
    db.session.add(sensor_hv_tail_bonding_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=SensorHVTailBondingTable.__tablename__,
        table_rows=sensor_hv_tail_bonding_record.id,
    )


def save_sensor_hv_tail_encapsulation_data(data_dict):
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
    db.session.add(sensor_hv_tail_encapsulation_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=SensorHVTailEncapsulationTable.__tablename__,
        table_rows=sensor_hv_tail_encapsulation_record.id,
    )


def save_hv_data(data_dict):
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

    db.session.add(hv_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=HVTable.__tablename__,
        table_rows=hv_record.id,
    )


def save_iv_data(data_dict):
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

    db.session.add(iv_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=IVTable.__tablename__,
        table_rows=iv_record.id,
    )


def save_sens_gluing(data_dict):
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
        stump_bridge_seh_id=int(data_dict.get("stump_bridge_seh_id")),  # Convert to int
        stump_bridge_gb_id=int(data_dict.get("stump_bridge_gb_id")),  # Convert to int
        jig_id=int(data_dict.get("jig_id")),  # Convert to int
        station_id=int(data_dict.get("station_id")),  # Convert to int
        glue_part_A_id=int(data_dict.get("part_A_batch_no")),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no")),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        date_time_id=date_time_id,  # Ensure this is correctly set
        user_id=user_id,  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
    )

    db.session.add(sensor_gluing_record)  # Add record to session
    db.session.commit()  # Commit transaction
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=SensorGluingTable.__tablename__,
        table_rows=sensor_gluing_record.id,
    )


def save_needle_data(data_dict):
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

    db.session.add(needle_metrology_record)  # Add to session
    db.session.commit()  # Commit transaction
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=NeedleMetrologyTable.__tablename__,
        table_rows=needle_metrology_record.id,
    )


def save_skeleton_data(data_dict):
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
    db.session.add(skeleton_record)  # Add to session
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=SkeletonTable.__tablename__,
        table_rows=skeleton_record.id,
    )


def save_skeleton_test_data(data_dict):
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
    db.session.add(skeleton_test_record)  # Add to session
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=SkeletonTestTable.__tablename__,
        table_rows=skeleton_test_record.id,
    )


def save_hybrid_gluing_data(data_dict):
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
        module_carrier_id=data_dict.get("module_carrier_id"),
        glue_part_A_id=int(data_dict.get("part_A_batch_no", 0)),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no", 0)),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        station_id=int(data_dict.get("station_id")),
        jig_id=int(data_dict.get("jig_id")),
        date_time_id=date_time_id,  # Ensure date_time_id is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure tempid is correctly set
        user_id=user_id,  # Ensure user_id is correctly set
    )
    db.session.add(hybrid_gluing_record)  # Add to session
    db.session.commit()  # Commit transaction
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=HybridGluingTable.__tablename__,
        table_rows=hybrid_gluing_record.id,
    )


def save_module_encapsulation_data(data_dict):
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


def save_module_encapsulation_glue_height_test_data(data_dict):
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
            jig_id=int(data_dict.get("jig_id")),
            files=data_dict.get("files"),
            comment=data_dict.get("comment"),
        )
    )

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


def save_pull_test_data(data_dict):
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


def save_sensor_hv_tail_pull_test_data(data_dict):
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


def save_wire_bonding_data(data_dict):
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

    db.session.add(wire_bonding_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=WireBondingTable.__tablename__,
        table_rows=wire_bonding_record.id,
    )


def save_noise_Gipht_data(data_dict):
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
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        root_file=data_dict.get("root_file"),
        arduino_yml_file=data_dict.get("arduino_yml_file"),
        hv_yml_file=data_dict.get("hv_yml_file"),
        lv_yml_file=data_dict.get("lv_yml_file"),
        iv_yml_file=data_dict.get("iv_yml_file"),
    )
    db.session.add(noise_test_Gipht_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=NoiseTestGiphtTable.__tablename__,
        table_rows=noise_test_Gipht_record.id,
    )


def save_module_final_data(data_dict):
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    user_id = get_current_user_id()
    module_final_record = ModuleFinalTable(
        module_name=data_dict.get("module_name"),
        # "working_datetime" is string convert to datetime and get date
        production_date=datetime.datetime.strptime(
            data_dict.get("working_datetime"), "%Y-%m-%dT%H:%M"
        ).date(),
        files=data_dict.get("files"),
        comment=data_dict.get("comment"),
        user_id=user_id,
        date_time_id=date_time_id,
        hybrid_gluing_id=data_dict.get("hybrid_gluing_id"),
    )
    db.session.add(module_final_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=ModuleFinalTable.__tablename__,
        table_rows=module_final_record.id,
    )


def save_station_to_db(form_dict):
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
    print(material_data)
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

        elif form_data_dict["material_type"] == "Other":
            materials = [
                OtherTable(
                    material_id=other_id,
                    material_receiver_common_id=material_common_id,
                )
                for other_id in form_data_dict["material_data"]["material_ids"]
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


def save_burnin_test_data(data_dict):
    working_datetime = data_dict.get("workingDate")
    if not working_datetime:
        raise ValueError("Working date is required!")
    temp_humi_dew_id = save_temp_humi_dew_to_db(
        {
            "temperature": float(data_dict.get("temperature", -999)),
            "dew_point": float(data_dict.get("dewPoint", -999)),
            "humidity": float(data_dict.get("humidity", -999)),
        }
    )

    date_time_id = save_datetime_to_db(working_datetime)
    user_id = get_current_user_id()

    module_id = (
        int(data_dict["module_id"][0])
        if isinstance(data_dict["module_id"], list)
        else int(data_dict["module_id"])
    )

    # Create a new BurninTestTable record
    burnin_test_record = BurninTestTable(
        tracker_monitor_root_file=data_dict.get("tracker_monitor_root_file", None),
        tracker_root_file=data_dict.get("tracker_root_file", None),
        press_supply_root_file=data_dict.get("press_supply_root_file", None),
        burnin_box_root_file=data_dict.get("burnnin_box_root_file", None),
        comment=data_dict.get("comment", ""),
        all_module=str(data_dict["module_id"]),
        user_id=user_id,  # Function to fetch current user ID
        date_time_id=date_time_id,
        temp_humi_dew_id=temp_humi_dew_id,
        hybri_gluing_id=module_id,  # Hybrid gluing foreign key
        station_id=int(data_dict.get("station_id", 0)),  # Convert station name to ID
    )

    # Add to session and commit
    db.session.add(burnin_test_record)
    db.session.commit()
    save_elog_to_db(
        date_time_id=date_time_id,
        user_id=user_id,
        action="added",
        table_name=BurninTestTable.__tablename__,
        table_rows=burnin_test_record.id,
    )

    return burnin_test_record


def update_record(model, primary_id, field_name, new_value):
    try:
        record = db.session.get(model, primary_id)
        if not record:
            return None
        if not hasattr(record, field_name):
            raise AttributeError(
                f"Field '{field_name}' does not exist in {model.__name__}"
            )

        setattr(record, field_name, new_value)
        db.session.commit()
        return record
    except Exception as e:
        db.session.rollback()
        raise e


@app.route("/edit_entry/<workflow_name>/<int:entry_id>", methods=["GET", "POST"])
def edit_entry(workflow_name, entry_id):

    model_class = workflow_model_map.get(workflow_name)
    if not model_class:
        flash(f"Workflow '{workflow_name}' not recognized.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry = db.session.get(model_class, entry_id)
    if not entry:
        flash("Entry not found!", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    form = EditEntryForm()
    user_id = get_current_user_id()

    if request.method == "GET":
        form.comment.data = entry.comment

    if form.validate_on_submit():
        entry.comment = form.comment.data

        if form.file.data:
            sub_directory = f"{workflow_name.lower().replace(' ', '_')}_resources"
            new_files = save_multi_files(form.file.data, sub_directory)

            if entry.files:
                existing = entry.files.strip().split(",")
                additional = new_files.strip().split(",")
                combined = existing + additional
                entry.files = ",".join(f.strip() for f in combined if f.strip())
            else:
                entry.files = new_files.strip()

        db.session.commit()
        current_datetime = datetime.datetime.now()

        save_elog_to_db(
            date_time_id=save_datetime_to_db(current_datetime),
            user_id=user_id,
            action="Updated",
            table_name=model_class.__tablename__,
            table_rows=entry.id,
        )


        flash(f"{workflow_name} entry updated successfully!", "success")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    return render_template(
        "edit_entry.html", form=form, entry_id=entry_id, workflow_name=workflow_name
    )


@app.route("/invalidate_entry/<workflow_name>/<int:entry_id>", methods=["POST"])
def invalidate_entry(workflow_name, entry_id):

    model_class = workflow_model_map.get(workflow_name)
    if not model_class:
        flash(f"Workflow '{workflow_name}' not recognized.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry = db.session.get(model_class, entry_id)
    if not entry:
        flash(f"Entry with ID {entry_id} not found in {workflow_name}.", "danger")
        return redirect(url_for("workflow_viewer_route", workflow_name=workflow_name))

    entry.valid = False
    current_datetime = datetime.datetime.now()
    user_id = get_current_user_id()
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


def get_port():
    default_port = 8080
    port_file = "utilities/user_port.json"
    username = os.popen(f"whoami").read().strip()

    with open(port_file) as f:
        json_data = json.load(f)

    if username in json_data:
        return json_data[username]
    else:
        return default_port


if __name__ == "__main__":
    port = get_port()
    print(f"\033[1mRunning the application on port: {port}\033[0m")
    app.run(host="0.0.0.0", port=port, debug=True)


