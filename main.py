from flask import Flask, session ,render_template, request,jsonify, url_for, redirect, flash, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy import Integer, String, Boolean, DateTime
from flask_login import UserMixin, login_user, LoginManager, current_user, logout_user
import os
from werkzeug.utils import secure_filename
from flask_bootstrap import Bootstrap5
from flask_ckeditor import CKEditor
from flask_login import UserMixin, login_user, LoginManager, login_required, current_user, logout_user
from sqlalchemy.exc import SQLAlchemyError
import json
import datetime
from sqlalchemy import inspect
import csv
import json
from sqlalchemy import func
from routes.resources_endpoints import endpoints_bp
from workflow_viewer import workflow_viewer
from save_form_database import SaveToDataBase

# below  import all the forms required , which is defined in the forms.py
from forms import (
    AddStationForm ,
    SensorVisualForm ,
    FEHVisualForm,
    SEHVisualForm,
    MainBridgeVisualForm,
    StumpBridgeVisualForm,
    KaptonGluing,
    SensorHVTailBondingForm,
    SensorHVTailPullTestForm,
    SensorKaptonHVIsolationTest,
    SensorHVTailEncapsulationForm,
    SensorIVTest ,
    SensorGluing,
    NeedleMetrologyForm,
    SkeletonTestForm,
    HybridGluingForm,
    ModuleEncapsulationForm ,
    PullTestForm,
    WireBondingForm,
    NoiseTestForm_GIPHT
)

#from database_table import User , Station , db
#TO DO: Need to change the import statement to import all the tables from database_table.py
from database_table_workflow_form import (
    db,
    UserTable,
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
    JigTable,
    VSensorTable,
    VFEHTable,
    VSEHTable,
    VMainBridgeTable,
    VStumpBridgeTable,
    KaptonGluingTable,
    HVTable,
    IVTable,
    SensorGluingTable,
    NeedleMetrologyTable,
    SkeletonTestTable,
    SensorHVTailPullTestTable,
    HybridGluingTable,
    ModuleEncapsulationTable,
    PullTestTable,
    WireBondingTable,
    NoiseTestGIPHTTable,
    BurninTestTable,
    SensorHVTailBondingTable,
    SensorHVTailEncapsulationTable,
)

#  create the flask object and follow some rules
app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret-key-goes-here_a'
# define the Folder path here

# app.config['UPLOAD_FOLDER'] = "static/uploads"

app.config["UPLOADS"]= "DATABASE/UPLOADS"
os.makedirs(app.config["UPLOADS"], exist_ok=True)
ckeditor = CKEditor(app)
Bootstrap5(app)

db_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'DATABASE/DB')
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{os.path.join(db_dir, "nisers.db")}'
db.init_app(app)

# Define save_get_file_url function which take the the form file data , save the data in a given folder and returns path
# this function is not being used right now
# __delete__
def save_get_file_url(file, sub_directory = ""):
    filename = secure_filename(file.filename)
    # check if file+sub_directory exist if not then create it
    os.makedirs(os.path.join(app.config['UPLOADS'], sub_directory), exist_ok=True)
    file_path = os.path.join(app.config['UPLOADS'], sub_directory, filename)
    file.save(file_path)
    return file_path

TABLE = {
    "User Table"                          : UserTable,
    "DateTime Table"                      : DateTimeTable,
    "Temperature and Humidity Dew Table"  : TempHumiDewTable,
    "Station Table"                       : StationTable,
    "Jig Table"                           : JigTable,
    "Sensor Table"                        : SensorTable,
    "FEH Table"                           : FEHTable,
    "SEH Table"                           : SEHTable,
    "Main Bridge Table"                   : MainBridgeTable,
    "Stump Bridge Table"                  : StumpBridgeTable,
    "Kapton Strips Table"                 : KaptonStripsTable,
    "Other Table"                         : OtherTable,
    "VTRx Table"                          : VTRxTable,
    "Ground Balancer Table"               : GroundBalancerTable,
    "Glue Table"                          : GlueTable,
    "VSensor Table"                       : VSensorTable,
    "VFEH Table"                          : VFEHTable,
    "VSEH Table"                          : VSEHTable,
    "VMain Bridge Table"                  : VMainBridgeTable,
    "VStump Bridge Table"                 : VStumpBridgeTable,
    "HV Table"                            : HVTable,
    "IV Table"                            : IVTable,
    "Skeleton Test Table"                 : SkeletonTestTable,
    "Needle Metrology Table"              : NeedleMetrologyTable,
    "Noise Test GIPHT Table"              : NoiseTestGIPHTTable,
    "Burn-in Test Table"                  : BurninTestTable,
    "Material Receiving Common Table"     : MaterialReceivingCommonTable,
    "Wire Bonding Table"                  : WireBondingTable,
    "Sensor HV Tail Bonding Table"        : SensorHVTailBondingTable,
    "Sensor HV Tail Pull Test Table"      : SensorHVTailPullTestTable,
    "Pull Test Table"                     : PullTestTable,
    "Kapton Gluing Table"                 : KaptonGluingTable,
    "Sensor HV Tail Encapsulation Table"  : SensorHVTailEncapsulationTable,
    "Sensor Gluing Table"                 : SensorGluingTable,
    "Hybrid Gluing Table"                 : HybridGluingTable,
    "Module Encapsulation Table"          : ModuleEncapsulationTable,
    "Bond Wire Table"                     : BondWireTable,
    "Wire Bonder Wedge Tool Table"        : WireBonderWedgeToolTable,
}

FORM_MAPPING_VISUAL_INSPECTION = {
   "sensor_visual": [SensorVisualForm,"sensor_id",SensorTable,VSensorTable],
    "FEH_visual": [FEHVisualForm,"feh_id",FEHTable,VFEHTable],
    "SEH_visual": [SEHVisualForm,"seh_id",SEHTable,VSEHTable],
    "main_bridge_visual": [MainBridgeVisualForm,"main_bridge_id",MainBridgeTable,VMainBridgeTable],
    "stump_bridge_visual": [StumpBridgeVisualForm,"stump_bridge_id",StumpBridgeTable,VStumpBridgeTable]
}
 
app.register_blueprint(endpoints_bp)
#Flask log-in  ,this part is crucial for authenticaton 

login_manager = LoginManager()
login_manager.init_app(app)

@login_manager.user_loader
def load_user(username):
    return db.get_or_404(UserTable ,username)

#upload folder for the images
# Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'DATABASE', 'UPLOADS')
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# Ensure upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

with app.app_context():
    db.create_all()

@app.route('/')
def home():
    if not current_user.is_authenticated:
        return render_template("index.html")
    else:
        return redirect(url_for('secrets'))

@app.route('/login',methods =["GET","POST"])
def login():
    if request.method =="POST":
        username = request.form.get("username")
        password = request.form.get("password")
        # Query the Users table based on the username
        result = db.session.execute(db.select(UserTable).where(UserTable.username == username)) # change niser to username later 
        user = result.scalar()
        count_result = db.session.execute(db.select(func.count()).select_from(UserTable))
        count = count_result.scalar()
        if count == 0 :
            hashed_password = generate_password_hash("niser123@")
            new_user_data = {
                "username": "niser",
                "password": hashed_password,
                "name": "NISER",
                "is_active": True
            }
            new_user = save_user_to_db(new_user_data)
            if not user :
                print("no user")
                return redirect(url_for('login'))
        else:
            print(f"There are {count} users in the database.")
            
            if user:
                if not user.is_active:
                    flash("Your account is inactive. Please contact support.")
                    return redirect(url_for('login'))

                # Verify password
                if check_password_hash(user.password, password):
                    login_user(user)
                    return redirect(url_for('secrets'))
                else:
                    flash("Incorrect password, please try again.")
            else:
                flash("User does not exist, please check your email.")

        # if user:
        #     if not user.is_active:
        #         flash("Your account is inactive. Please contact support.")
        #         return redirect(url_for('login'))
            
        #     # Verify password
        #     if user.password == password:
        #         login_user(user)
        #         return redirect(url_for('secrets'))
        #     else:
        #         flash("Incorrect password, please try again.")
        # else:
        #     flash("User does not exist, please check your email.")
    return render_template("login.html")

@app.route('/secrets')
@login_required
def secrets():
    return render_template("home.html")

@app.route('/workflow_editor')
@login_required
def work_flow():
    return render_template("workflow_editor.html")

@app.route('/workflow_viewer')
def workflow_viewer_route():
    return workflow_viewer()
# when you click on the modules in the homepage this method is called and modules.html is rendered

@app.route('/modules')
@login_required
def show_module():
    return render_template("modules.html")
# TABLES = {'Users': UserTable, "material_receiver" : MaterialReceivingCommonTable}
@app.route("/show_database_table", methods=["GET", "POST"])
@login_required
def show_database_table():
    directory = app.config["UPLOADS"]
    files = os.listdir(directory)
    files = [f for f in files if os.path.isfile(os.path.join(directory, f))]
    selected_table = request.form.get("table_name", "Users")
    model = TABLES.get(selected_table, UserTable)
    columns = [column.name for column in model.__table__.columns]
    rows = model.query.all()
    rows_data = [{column: getattr(row, column) for column in columns} for row in rows]
    return render_template("show_db_table.html", files=files, directory=directory, tables=TABLES.keys(), selected_table=selected_table, columns=columns, rows=rows_data)

@app.route('/download/<filename>')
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
@app.route('/module_report')
@login_required
def module_report():
    return render_template("module_report.html")

    
'''
 this portion is the activated when stations is clicked basically it shows all the stations that are available in the database and gives a options to add more stations 
'''

@app.route('/stations')
@login_required
def stations():
    with app.app_context():
        result = db.session.execute(db.select(StationTable).order_by(StationTable.id))
        all_stations = result.scalars().all()
        return render_template("all_stations.html",all_stations = all_stations,user_name = current_user.username)
   
'''
This show_form functions adds the new station to the database and redirect to the the method stations page after successfull completion 

'''
@app.route("/station_form" ,methods=["GET","POST"])
@login_required
def show_form():
    form = AddStationForm()
    if form.validate_on_submit():
        time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S%.%f")
        img_name = f"station_img_{time_stamp}.png"
        form_data_dict = get_add_station_form_data(form,img_name)
        print(form_data_dict)
        save_station_to_db(form_data_dict)
        return redirect(url_for('stations'))
        
    if current_user.is_authenticated:
        form.station_operator.data = current_user.username  # Set station_operator to current user's name
        form.station_operator.render_kw = {'readonly': True}
    return render_template("add_station_form.html",form = form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# this part meant for downloding the report corresponding to a perticular module

@app.route('/download_module_report')
@login_required
def download_module_report():
    return send_from_directory("static", path="files/cheat_sheet.pdf")


'''
 here the main thing comes , in the workflow page when you select a process , the num gets it's value which is defined in the workflow.html have a look , that number will tell(see the logic below)  which form to show and after we have to save the data entered in the form to the database once the form is validated 
  Also the visual_inspection.html renders the form
'''

@app.route('/add_data', methods=["GET", "POST"])
@login_required
def add_data():
    workflow_name = request.args.get('workflow_name', 'Workflow Editor')

    # Initialize breadcrumbs
    breadcrumbs = [("Home", url_for('home')), ("Workflow Editor", url_for('work_flow'))]


    if workflow_name=="Material Receiver" :
        if request.method == "POST":
            print("all files", request.files)
            filenames_cs = save_multi_request_files(request.files, filename_starts_with=request.form.getlist('material_type[]')[0], sub_directory = "material_receiver_resources")
            form_data_dict = material_receiver_form_dict(request.form, filenames_cs)
            print("form data dict", form_data_dict)
            save_material_receiving_data_to_db(form_data_dict)
            return redirect(url_for('work_flow'))
        else:
            return render_template("material_reciever.html",breadcrumbs=breadcrumbs,select_material="Jig",station_names = get_station_info())
    elif workflow_name == "Visual Inspection":
        return render_template("visual_type.html", breadcrumbs=breadcrumbs)

    elif workflow_name == "Kapton Gluing":
        form = KaptonGluing()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.kapton_long_strips.choices = get_field_values_with_id(KaptonStripsTable,"kapton_id")
        form.kapton_short_strips.choices = get_field_values_with_id(KaptonStripsTable,"kapton_id")
        form.part_A_batch_no.choices = get_field_values_with_id(GlueTable,"glue_batch_id")
        form.part_B_batch_no.choices =  get_field_values_with_id(GlueTable,"glue_batch_id")
        form.jig_id.choices = get_field_values_with_id(JigTable,"name")
        form.station.choices = get_station_info()
        if is_choice_empty(workflow_name,form):
            workflow_name=="Material Receiver"
            return redirect(url_for('add_data',workflow_name="Material Receiver"))

        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.multi_file.data, filename_starts_with = "kapton_glue", sub_directory = "kapton_gluing_resources")
            data_dict = get_dict_kapton_gluing_form(form,filenames_cs)
            save_kapton_data(data_dict)
            #SaveToDataBase().save_kapton_gluing_form(form,db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor HV Tail Bonding":
        form = SensorHVTailBondingForm()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.bond_wire_id.choices = get_field_values_with_id(BondWireTable, "spool_no")
        form.wire_bonder_wedge_tool_id.choices = get_field_values_with_id(WireBonderWedgeToolTable, "wedge_no")
        form.station_id.choices = get_station_info()
        if is_choice_empty(workflow_name,form):
            workflow_name=="Material Receiver"
            return redirect(url_for('add_data',workflow_name="Material Receiver"))

        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.files.data, filename_starts_with="sensor_hv_tail_bonding", sub_directory="sensor_hv_tail_bonding_resources")
            data_dict = get_dict_sensor_hv_tail_bonding_form(form, filenames_cs)
            save_sensor_hv_tail_bonding_data(data_dict)
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor HV Tail Pull Test":
        form = SensorHVTailPullTestForm()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.station.choices = get_station_info()
        form.jig.choices = get_field_values_with_id(JigTable,"name")
        if form.validate_on_submit():
            excel_filename = save_single_file(form.excel_file.data, filename_starts_with="sensor_hv_tail_pull_test", sub_directory="sensor_hv_tail_pull_test_resources")
            filenames_cs = multi_files = save_multi_files(form.files.data, filename_starts_with="sensor_hv_tail_pull_test", sub_directory="sensor_hv_tail_pull_test_resources")
            sensor_hv_tail_pull_test_data_dict = get_sensor_hv_tail_pull_test_form_data(form, excel_filename, filenames_cs)
            save_sensor_hv_tail_pull_test_data(sensor_hv_tail_pull_test_data_dict)
            print(sensor_hv_tail_pull_test_data_dict)
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor HV Tail Encapsulation":
        form = SensorHVTailEncapsulationForm()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.glue_part_A_id.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.glue_part_B_id.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.station_id.choices = get_station_info()
        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.files.data, filename_starts_with="sensor_hv_tail_encapsulation", sub_directory="sensor_hv_tail_encapsulation_resources")
            data_dict = get_dict_sensor_hv_tail_encapsulation_form(form, filenames_cs)
            save_sensor_hv_tail_encapsulation_data(data_dict)
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor-Kapton HV Isolation Test":
        form = SensorKaptonHVIsolationTest()
        sensor_type_ids = [(sensor[0],f"{sensor[1]} ({sensor[2]})") for sensor in get_field_values_with_id(SensorTable, "sensor_id","sensor_type") if sensor[2]]
        form.sensor_id.choices = sensor_type_ids
        form.station.choices = get_station_info()
        # form.sensor_id.choices = [(sensor.sensor_id, sensor.sensor_id) for sensor in sensor_ids]
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            hv_csv_filename_extension = form.hv_csv.data.filename.split(".")[-1]
            other_filename_extension = form.image.data.filename.split(".")[-1]
            hv_csv_filename = f"hv_csv_{time_stamp}.{hv_csv_filename_extension}"
            other_filename = f"hv_other_{time_stamp}.{other_filename_extension}"
            dict_hv_data = get_dict_hv_form(form,hv_csv_filename,other_filename)
            print(dict_hv_data)
            save_hv_data(dict_hv_data)
            #SaveToDataBase().save_hv_iv_form(form, db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor IV Test":
        form = SensorIVTest()
        # form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id","sensor_type")
        sensor_type_ids = sensor_type_ids = [(sensor[0],f"{sensor[1]} ({sensor[2]})") for sensor in get_field_values_with_id(SensorTable, "sensor_id","sensor_type") if sensor[2]]        
        form.sensor_id.choices = sensor_type_ids
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            iv_csv_filename_extension = form.iv_csv.data.filename.split(".")[-1]
            other_filename_extension = form.image.data.filename.split(".")[-1]
            iv_csv_filename = f"iv_csv_{time_stamp}.{iv_csv_filename_extension}"
            other_filename = f"iv_other_{time_stamp}.{other_filename_extension}"
            dict_iv_data = get_dict_iv_form(form,iv_csv_filename,other_filename)
            save_iv_data(dict_iv_data)
            print("iv test data ",dict_iv_data)
            #SaveToDataBase().save_hv_iv_form(form, db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Sensor Gluing":
        breadcrumbs.append(("Sensor Gluing", "#"))
        form = SensorGluing()
        form.part_A_batch_no.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.part_B_batch_no.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.jig_id.choices = get_field_values_with_id(JigTable, "name")
        form.top_sensor_id.choices = sensor_type_ids = [(sensor[0],f"{sensor[1]} ({sensor[2]})") for sensor in get_field_values_with_id(SensorTable, "sensor_id","sensor_type") 
                                                        if sensor[2]=="Top Sensor"]
        form.bottom_sensor_id.choices = sensor_type_ids = [(sensor[0],f"{sensor[1]} ({sensor[2]})") for sensor in get_field_values_with_id(SensorTable, "sensor_id","sensor_type") 
                                                        if sensor[2]=="Bottom Sensor"]
        form.main_bridge_id.choices = get_field_values_with_id(MainBridgeTable, "main_bridge_id")
        form.stump_bridge_id.choices = get_field_values_with_id(StumpBridgeTable, "stump_bridge_id")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.multi_file.data, filename_starts_with = "sensor_gluing", sub_directory = "sensor_gluing_resources")
            dict_sensor_gluing_data = get_dict_sensor_gluing_form(form, filenames_cs)
            print(dict_sensor_gluing_data)
            save_sens_gluing(dict_sensor_gluing_data)
            #SaveToDataBase().save_sensor_gluing_form(form, db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name =="Needle Metrology":
        form = NeedleMetrologyForm()
        form.bare_module_id.choices = get_field_values_with_id(SensorGluingTable, "bare_module_id")
        form.station.choices = get_station_info()
        # form.bare_module_id.choices = [(bare_module.bare_module_id, bare_module.bare_module_id) for bare_module in bare_module_ids]
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            csv_excel_file_extension = form.csv_excel.data.filename.split(".")[-1]
            image_file_extension = form.image.data.filename.split(".")[-1]
            csv_excel_file = f"Needle_csv_excel_{time_stamp}.{csv_excel_file_extension}"
            image_file = f"image_file_{time_stamp}.{image_file_extension}"
            data_needle_form = get_dict_needle_metrology(form,csv_excel_file,image_file)
            print(data_needle_form)
            save_needle_data(data_needle_form)
            #SaveToDataBase().save_needle_metrology_form( form, db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Skeleton Test":
        form = SkeletonTestForm()
        form.FEH_L.choices = get_field_values_with_id(FEHTable, "feh_id")
        form.FEH_R.choices = get_field_values_with_id(FEHTable, "feh_id")
        form.SEH.choices = get_field_values_with_id(SEHTable, "seh_id")
        form.VTRx.choices = get_field_values_with_id(VTRxTable, "vt_rx_id")
        form.ground_balancer_id.choices = get_field_values_with_id(GroundBalancerTable, "ground_balancer_id")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            filename_extension = form.file.data.filename.split(".")[-1]
            filename = f"skeleton_{time_stamp}.{filename_extension}"
            skeleton_dict = get_skeleton_test_form_data(form,filename)
            print(skeleton_dict)
            save_skeleton_data(skeleton_dict)
            #SaveToDataBase().save_skeleton_test_form( form, db, app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Hybrid Gluing":
        form = HybridGluingForm()
        form.bare_module_id.choices = get_field_values_with_id(SensorGluingTable,"bare_module_id")
        form.skeleton_id.choices = get_field_values_with_id(SkeletonTestTable,"skeleton_id")
        form.part_A_batch_no.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.part_B_batch_no.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.multi_file.data, filename_starts_with = "hybrid_gluing", sub_directory = "hybrid_gluing_resources")
            hybrid_data_dict = get_hybrid_gluing_form_data(form, filenames_cs)
            print(hybrid_data_dict)
            save_hybrid_gluing_data(hybrid_data_dict)
            #SaveToDataBase().save_hybrid_gluing_form( form ,db ,app.config['UPLOADS'])
            return redirect(url_for('work_flow'))

    elif workflow_name == "Module Encapsulation":
        form = ModuleEncapsulationForm()
        form.module_id.choices = get_field_values_with_id(HybridGluingTable,"module_id")
        form.glue_a.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.glue_b.choices = get_field_values_with_id(GlueTable, "glue_batch_id")
        form.jig.choices = get_field_values_with_id(JigTable,"name")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            filenames_cs = save_multi_files(form.multi_file.data, filename_starts_with = "module_encapsulation", sub_directory = "module_encapsulation_resources")
            module_encapsulation_data_dict = get_module_encapsulation_form_data(form, filenames_cs)
            save_module_encapsulation_data(module_encapsulation_data_dict)
            print(module_encapsulation_data_dict)
            return redirect(url_for('work_flow'))

    elif workflow_name == "Pull Test":
        form = PullTestForm()
        form.sensor_id.choices = get_field_values_with_id(SensorTable, "sensor_id")
        form.station.choices = get_station_info()
        form.jig.choices = get_field_values_with_id(JigTable,"name")
        form.quadrant.choices = ["Bottom Left", "Bottom Right", "Top Left", "Top Right"]
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            excel_file_extension = form.excel_file.data.filename.split(".")[-1]
            image_extension = form.image.data.filename.split(".")[-1]
            excel_file_name = f"pull_test_{time_stamp}.{excel_file_extension}"
            if image_extension:
                image_name = f"pull_test_{time_stamp}.{image_extension}"
            else:
                image_name = ""
            pull_test_data_dict = get_pull_test_form_data(form, excel_file_name, image_name)
            save_pull_test_data(pull_test_data_dict)
            print(pull_test_data_dict)
            return redirect(url_for('work_flow'))


    elif workflow_name == "Wire Bonding":
        form = WireBondingForm()
        form.module_id.choices = get_field_values_with_id(HybridGluingTable, "module_id")
        form.station.choices = get_station_info()
        form.top_jig.choices = get_field_values_with_id(JigTable,"name")
        form.bottom_jig.choices = get_field_values_with_id(JigTable,"name")
        form.bond_wire_id.choices = get_field_values_with_id(BondWireTable,"spool_no")
        form.wedge_tool_id.choices = get_field_values_with_id(WireBonderWedgeToolTable,"wedge_no")
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")

            filename_extension = original_filename.split(".")[-1]
            if filename_extension:
                filename = f"wire_bonding_{time_stamp}.{filename_extension}"
            else:
                filename = ""
            data_dict = wire_bonding_form_dict(form,filename)
            save_wire_bonding_data(data_dict)
            return redirect(url_for('work_flow'))

    elif workflow_name == "Noise Test GIPHT":
        form = NoiseTestForm_GIPHT()
        form.module_id.choices = get_field_values_with_id(HybridGluingTable,"module_id")
        form.station.choices = get_station_info()
        if form.validate_on_submit():
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            file_dict = {
    "aldrino_file": f"aldrino_{time_stamp}.yml",
    "hv_file": f"hvfile_{time_stamp}.png",
    "lv_file": f"lvfile_{time_stamp}.csv",
    "iv_file": f"ivfile_{time_stamp}.txt",
    "root_file": f"data_{time_stamp}.root"
}
            data_dict = get_noise_test_GIPHT_form_data(form,file_dict)
            save_noise_GIPHT_data(data_dict)
            print(data_dict)
            return redirect(url_for('work_flow'))
    elif workflow_name == "Burnin Test":
        if request.method =="POST":
            time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
            file_dict = {
    "tracker_root_file": f"tracker_root_{time_stamp}.root",
    "tracker_monitor_root_file": f"tracker_monitor_{time_stamp}.root",
    "press_supply_root_file": f"press_supply_{time_stamp}.root",
    "burnnin_box_root_file": f"burnin_box_{time_stamp}.root"
}
            data_dict   = burnin_form_dict(request.form, file_dict)
            save_burnin_test_data(data_dict)
            print(data_dict)
            return redirect(url_for('work_flow'))
        return render_template("BurninTest.html",module_ids =get_field_values_with_id(HybridGluingTable,"module_id"),station_names=get_station_info())
    return render_template("visual_inspection.html", form=form, process_name=workflow_name, breadcrumbs=breadcrumbs)


def get_dict_form_visual(form,filenames_cs,material_type):
    return {
        "material_type":material_type, 
        "material_id": int(form.material_id.data),
        "station": int(form.station.data),
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
        "files": filenames_cs,
        "comment": form.comment.data
    }

# < ---------------------- Visual Inspection Part ------------------------------
@app.route('/visual_inspection_data', methods=["GET", "POST"])
@login_required

def visual_inspection_data():
    material_type = request.args.get("material_type")
    material_list = FORM_MAPPING_VISUAL_INSPECTION[material_type]
    visual_material_form = material_list[0]()
    visual_material_form.station.choices = get_station_info()
    visual_material_form.material_id.choices = get_field_values_with_id(material_list[2], material_list[1])
    if visual_material_form.validate_on_submit():
        filenames_cs = save_multi_files(visual_material_form.multi_file.data, filename_starts_with = f"visual_{material_type}", sub_directory = "visual_inspection_resources")
        form_dict_data = get_dict_form_visual(visual_material_form,filenames_cs,material_type)
        print(form_dict_data)
        print(save_datetime_to_db(form_dict_data["working_datetime"]))
        save_visual_data_to_db(form_dict_data,material_list)
        return redirect(url_for('work_flow'))
    return render_template("visual_inspection.html",form = visual_material_form)

def get_station_info():
    stations = db.session.query(StationTable.id, StationTable.station_name).all()
    formatted_stations = [(station_id,station_name) for station_id, station_name in stations]
    return formatted_stations

def get_field_values_with_id(model, *field_names):
    try:
        # Get the primary key field name dynamically
        primary_key = inspect(model).primary_key[0].name  
        
        # Ensure all requested fields exist in the model
        fields = [getattr(model, field_name) for field_name in field_names]
        
        # Query the database for the primary key and requested fields
        query_results = db.session.query(getattr(model, primary_key), *fields).all()
        
        return [tuple(record) for record in query_results]
    
    except AttributeError as e:
        raise ValueError(f"One or more fields do not exist in {model.__name__}: {e}")

def is_choice_empty(workflow_name: str, form: object) -> bool:
    workflows_choices = {
"Visual Inspection": [
    "sensor_id", "feh_id", "seh_id", "main_bridge_id", "stump_bridge_id"
],
"Kapton Gluing": [
    "sensor_id", "part_A_batch_no", "part_B_batch_no", 
    "jig_id", "station"
],
 "Sensor HV Tail Bonding": [
     "sensor_id", "jig_id", "bond_wire_id",
     "wire_bonder_wedge_tool_id", "station"
 ],
 "Sensor HV Tail Pull Test": [
     "module_id", "station", "jig"
 ],
 "Sensor HV Tail Encapsulation": [
     "sensor_id", "jig_id", "glue_part_A_id",
     "glue_part_B_id", "station"
 ],
"Sensor-Kapton HV Isolation Test": [
    "sensor_id", "station"
],
"Sensor IV Test": [
    "sensor_id", "station"
],
"Sensor Gluing": [
    "part_A_batch_no", "part_B_batch_no", "jig_id", 
    "top_sensor_id", "bottom_sensor_id", "main_bridge_id", 
    "stump_bridge_id", "station"
],
"Needle Metrology": [
    "bare_module_id", "station"
],
"Skeleton Test": [
    "FEH_L", "FEH_R", "SEH", "VTRx", 
    "ground_balancer_id", "station"
],
"Hybrid Gluing": [
    "bare_module_id", "skeleton_id", 
    "part_A_batch_no", "part_B_batch_no", "station"
],
"Module Encapsulation": [
    "module_id", "glue_a", "glue_b", 
    "jig", "station"
],
"Wire Bonding": [
    "module_ids", "station_names"
],

"Noise Test GIPHT": [
    "module_id", "station"
],
"Burnin Test": [
    "module_ids", "station_names"
]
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

def save_get_file_url(file, filename, sub_directory = ""):
    filename = secure_filename(filename)
    try:
        os.makedirs(os.path.join(app.config['UPLOADS'], sub_directory), exist_ok=True)
        file_path = os.path.join(app.config['UPLOADS'], sub_directory, filename)
        file.save(file_path)
        return filename
    except:
        print("Failed to save the file")
        return None

def save_single_file(file, filename_starts_with, sub_directory = ""):
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    filename_extension = file.filename.split(".")[-1]
    filename = f"{filename_starts_with}_{time_stamp}.{filename_extension}"
    try:
        os.makedirs(os.path.join(app.config['UPLOADS'], sub_directory), exist_ok=True)
        file_path = os.path.join(app.config['UPLOADS'], sub_directory, filename)
        file.save(file_path)
        return filename
    except:
        print("Failed to save the file")
        return None

def save_multi_files(files, filename_starts_with, sub_directory = ""):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(app.config['UPLOADS'], sub_directory), exist_ok=True)
        for file in files:
            if file.filename:
                filename_extension = file.filename.split(".")[-1]
                filename = f"{filename_starts_with}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                filename = secure_filename(filename)
                file_path = os.path.join(app.config['UPLOADS'], sub_directory, filename)
                file.save(file_path)
                filenames.append(filename)

        filename_cs = ",".join(filenames) if filenames else None
        #print(f"comma separated filenames: {filename_cs}")
        return filename_cs

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None

def save_multi_request_files(request_files, filename_starts_with, sub_directory = ""):
    filenames = []
    time_stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S.%f")
    try:
        os.makedirs(os.path.join(app.config['UPLOADS'], sub_directory), exist_ok=True)
        # request_file is werkzeug.datastructures.structures.ImmutableMultiDict
        for key in request_files:
            files = request_files.getlist(key)
            print(f"key: {key}, files: {files}")

            for file in files:
                if file.filename:
                    filename_extension = file.filename.split(".")[-1]
                    filename = f"{filename_starts_with}_{time_stamp}_{len(filenames)+1}.{filename_extension}"
                    filename = secure_filename(filename)
                    file_path = os.path.join(app.config['UPLOADS'], sub_directory, filename)
                    file.save(file_path)
                    filenames.append(filename)

        return ",".join(filenames) if filenames else None

    except Exception as e:
        print(f"Failed to save files: {e}")
        return None

def get_add_station_form_data(form,img_name):
    return {
        "station_name": form.station_name.data,
        "station_img": save_get_file_url(form.station_img.data, img_name, sub_directory = "station_resources"),  # Station Image upload
        "station_remarks": form.station_remarks.data,
        "station_created_at": form.station_created_at.data.strftime('%Y-%m-%d %H:%M:%S') if form.station_created_at.data else None,
        "station_location": form.station_location.data,
        "station_is_active": form.station_is_active.data,  # Boolean field
        "station_operator": form.station_operator.data,
        "station_iteration_number": form.station_iteration_number.data
    }

def material_receiver_form_dict(form ,filename_cs):
    materials = {"material_type":None,"common_data":None,"material_data":None}
    materials["common_data"] = {"received_from":form.get('received_from', 'Unknown'),"po_number": form.get('po_number', 'Unknown'), "date":form.get('date', 'Unknown'),
                                "temperature":form.get('temperature', 'Unknown'),"humidity":form.get('humidity', 'Unknown'), "dew_point":form.get('dew_point', 'Unknown'), "station_id":int(form.get('station_name', 'Unknown')),
                                "material_comment":form.get('material_comment', ''),"img_url":None}
    material_data = {"Sensor":None,"FEH":None,"SEH":None,"Main Bridge":None ,"Stump Bridge":None,"Glue":None,"Kapton Strips":None,
                     "Optical Fibre":None ,"Bond Wire":None , "Other":[]}
    for file_key in request.files:
            file = request.files[file_key]
            if file.filename:
                # filename = "filename"
                filename = filename_cs
                materials["common_data"]["files"]=filename
            else:
                print(f"Empty file upload: {file_key}")
    materials["material_type"]=form.getlist('material_type[]')[0]
    if form.getlist('material_type[]')[0]=="Glue":
        materials["material_data"]={"material_ids":form.getlist('material_id[]'),"expiry_dates":form.getlist('expiry_date[]')}

    elif form.getlist('material_type[]')[0]=="Bond Wire":
        materials["material_data"]={"material_ids":form.getlist('material_id[]'),"expiry_dates":form.getlist('expiry_date[]'),"spool_numbers": form.getlist('spool_number[]') ,
                                    "wedge_tool_numbers":form.getlist('wedge_tool_no[]')}
    else :
        print("else")
        materials["material_data"]={"material_ids":form.getlist('material_id[]')}
    return materials

def get_dict_kapton_gluing_form(form,filenames_cs):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
        "sensor_id": form.sensor_id.data,
        "sensor_type": form.sensor_type.data,
        "cooling_points": form.cooling_points.data,
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "kapton_long_strips": form.kapton_long_strips.data,
        "kapton_short_strips": form.kapton_short_strips.data,
        "jig_no": form.jig_id.data,
        "station_id":int(form.station.data),
        "files": filenames_cs,
        "comment": form.comment.data
    }

def get_dict_sensor_hv_tail_bonding_form(form, files_name):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "bond_wire_id": form.bond_wire_id.data,
        "wire_bonder_wedge_tool_id": form.wire_bonder_wedge_tool_id.data,
        "station_id": form.station_id.data,
        "comment": form.comment.data,
        "files": save_get_file_url(form.files.data, files_name, sub_directory="sensor_hv_tail_bonding_resources"),
         
    }

def get_dict_sensor_hv_tail_encapsulation_form(form, filenames_cs):
    return {
        "preparation_time": form.preparation_time.data,
        "comment": form.comment.data,
        "files": filenames_cs,  # Save multiple file names
        "sensor_id": form.sensor_id.data,
        "jig_id": form.jig_id.data,
        "glue_part_A_id": form.glue_part_A_id.data,
        "glue_part_B_id": form.glue_part_B_id.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id": form.station_id.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data
    }

def get_dict_hv_form(form,hv_csv_filename,other_filename):
    return {
    "temp": form.temp.data,
    "humidity": form.humidity.data,
    "dew_point": form.dew_point.data,
    "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
    "sensor_id": form.sensor_id.data,
    "station_id":int(form.station.data),
    "cooling_points": form.cooling_points.data,
    "hv_csv": save_get_file_url(form.hv_csv.data, hv_csv_filename, sub_directory = "hv_form_resources"),  # CSV file upload
    "image": save_get_file_url(form.image.data, other_filename, sub_directory = "hv_form_resources"),  # Optional image upload
    "comment": form.comment.data,
    }

def get_dict_iv_form(form,iv_csv_filename,other_filename):
    return {
    "temp": form.temp.data,
    "humidity": form.humidity.data,
    "dew_point": form.dew_point.data,
    "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M'),
    "sensor_id": form.sensor_id.data,
    "station_id":int(form.station.data),
    "cooling_points": form.cooling_points.data,
    "iv_csv": save_get_file_url(form.iv_csv.data, iv_csv_filename, sub_directory = "iv_form_resources"),  # CSV file upload
    "image": save_get_file_url(form.image.data, other_filename, sub_directory = "iv_form_resources"),  # Optional image upload
    "comment": form.comment.data,
    }

def get_dict_sensor_gluing_form(form, filenames_cs):
    data_dict = {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "bare_module_id": form.bare_module_id.data,
        "top_sensor_id": form.top_sensor_id.data,
        "bottom_sensor_id": form.bottom_sensor_id.data,
        "main_bridge_id": form.main_bridge_id.data,
        "stump_bridge_id": form.stump_bridge_id.data,
        "module_spacing": form.module_spacing.data,
        "cooling_points": form.cooling_points.data,
        "jig_id": form.jig_id.data,
        "station_id":int(form.station.data),
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "files": filenames_cs,
        "comment": form.comment.data,
    }
    return data_dict

def get_dict_needle_metrology(form,csv_excel_file,image_file):
    data_dict ={
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "bare_module_id": form.bare_module_id.data,
        "station_id":int(form.station.data),
        "x_coordinate": form.x_coordinate.data,
        "y_coordinate": form.y_coordinate.data,
        "del_theta": form.del_theta.data,
        "csv_excel": save_get_file_url(form.csv_excel.data, csv_excel_file, sub_directory = "needle_metrology_resources"),
        "image": save_get_file_url(form.image.data, image_file, sub_directory = "needle_metrology_resources"),
        "comment": form.comment.data
    }
    return data_dict

def get_skeleton_test_form_data(form,filename):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "skeleton_id": form.skeleton_id.data,
        "FEH_L": form.FEH_L.data,
        "FEH_R": form.FEH_R.data,
        "SEH": form.SEH.data,
        "VTRx": form.VTRx.data,
        "ground_balancer_id": form.ground_balancer_id.data,
        "station_id":int(form.station.data),
        "file": save_get_file_url(form.file.data, filename, sub_directory = "skeleton_test_resources"),
        "comment": form.comment.data
    }

def get_hybrid_gluing_form_data(form, filenames_cs):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "module_id": form.module_id.data,
        "bare_module_id": form.bare_module_id.data,
        "skeleton_id": form.skeleton_id.data,
        "part_A_batch_no": form.part_A_batch_no.data,
        "part_B_batch_no": form.part_B_batch_no.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "station_id":int(form.station.data),
        "files": filenames_cs,
        "comment": form.comment.data,
    }

def get_module_encapsulation_form_data(form, filenames_cs):
    return {
        "temp":form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "module_id": form.module_id.data,
        "glue_a": form.glue_a.data,
        "glue_b": form.glue_b.data,
        "glue_prepared_at": form.glue_prepared_at.data,
        "jig": form.jig.data,
        "station": form.station.data,
        "comment": form.comment.data,
        "files": filenames_cs
    }

def get_pull_test_form_data(form, excel_file, image_name):
    return {
        "temp":form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "module_id": form.module_id.data,
        "station": form.station.data,
        "jig": form.jig.data,
        "quadrant": form.quadrant.data,
        "excel_file": save_get_file_url(form.excel_file.data, excel_file, sub_directory = "pull_test_resources"),
        "comment": form.comment.data,
        "img":save_get_file_url(form.img.data, image_name, sub_directory = "pull_test_resources"),
    }

def get_sensor_hv_tail_pull_test_form_data(form, excel_filename, filenames_cs):
    return {
        "temp":form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "module_id": form.module_id.data,
        "station": form.station.data,
        "jig": form.jig.data,
        "excel_file": excel_file,
        "comment": form.comment.data,
        "files": filenames_cs
    }

def get_noise_test_GIPHT_form_data(form,file_dict):
    return {
        "temp": form.temp.data,
        "humidity": form.humidity.data,
        "dew_point": form.dew_point.data,
        "working_datetime": form.working_datetime.data.strftime('%Y-%m-%dT%H:%M') if form.working_datetime.data else None,
        "module_id": form.module_id.data,
        "station_id":int(form.station.data),
        "aldrino_file": save_get_file_url(form.upload_folder1.data, file_dict["aldrino_file"], sub_directory = "noise_test_resources"),  # Aldrino File
        "hv_file": save_get_file_url(form.upload_folder2.data, file_dict["hv_file"], sub_directory = "noise_test_resources"),  # HV File
        "lv_file": save_get_file_url(form.upload_folder3.data, file_dict["lv_file"], sub_directory = "noise_test_resources"),
        "iv_file": save_get_file_url(form.upload_folder4.data, file_dict["iv_file"], sub_directory = "noise_test_resources"),  # IV File
        "root_file": save_get_file_url(form.upload_folder5.data, file_dict["root_file"], sub_directory = "noise_test_resources"),  # ROOT File
        "comment": form.comment.data,
    }

def wire_bonding_form_dict(form, img_name):
    return {
            "module_id":form.get('module_id'),
            "station_name":form.get("station_name"),
            "temparature":form.get('temperature'),
            "dewpoint":form.get('dewpoint'),
            "humidity":form.get('humidity'),
            "working_datetime":form.get('date', 'Unknown'),
            "comment":form.get('comment'),
            "img_url":save_get_file_url(form.image.data, img_name, sub_directory = "wire_bonding_resources")
     }

def burnin_form_dict(form, file_dict):
                data_dict = {
                    "temperature": form.get('temperature'),
                    "humidity": form.get('humidity'),
                    "dewPoint": form.get('dewPoint'),
                    "workingDate": form.get('workingDate'),
                    "station_name":form.get("station_name"),
                    "module_id": form.getlist('module_id_left[]')+form.getlist('module_id_right[]'),
                    "comment": form.get('comments'),
                    "tracker_root_file": None,
                    "tracker_monitor_root_file": None,
                    "press_supply_root_file":None,
                    "burnnin_box_root_file":None
                }

                if 'Tracker ROOT File' in request.files:
                    tracker_root = request.files['Tracker ROOT File']
                    if tracker_root:
                        data_dict["tracker_root_file"] = save_get_file_url(tracker_root, file_dict["tracker_root_file"], sub_directory = "burnin_test_resources")

                if 'Tracker Monitor ROOT File' in request.files:
                    tracker_monitor_file = request.files['Tracker Monitor ROOT File']
                    if tracker_monitor_file:
                        data_dict["tracker_monitor_root_file"] = save_get_file_url(tracker_monitor_file,file_dict["tracker_monitor_root_file"], sub_directory = "burnin_test_resources")
                if 'Press Supply ROOT File' in request.files:
                    press_supply_file = request.files['Press Supply ROOT File']
                    if press_supply_file:
                        data_dict["press_supply_root_file"] = save_get_file_url(press_supply_file, file_dict["press_supply_root_file"], sub_directory = "burnin_test_resources")

                if "Press Supply ROOT File" in request.files:
                    burnin_box_file = request.files['Press Supply ROOT File']
                    if burnin_box_file:
                        data_dict["burnnin_box_root_file"] = save_get_file_url(burnin_box_file, file_dict["burnnin_box_root_file"], sub_directory = "burnin_test_resources")

                return data_dict

def save_user_to_db(user_data: dict):
    valid_fields = {column.name for column in UserTable.__table__.columns}
    filtered_data = {k: v for k, v in user_data.items() if k in valid_fields}
    
    user = UserTable(**filtered_data)
    
    try:
        db.session.add(user)
        db.session.commit()
        return user
    except Exception as e:
        db.session.rollback()
        raise e

def save_datetime_to_db(working_datetime):
    working_datetime_value = working_datetime
    if not working_datetime_value:
        raise ValueError("The 'working_datetime' field is required.")
    try:
        if isinstance(working_datetime_value, str):
            working_datetime_value = datetime.datetime.strptime(working_datetime_value, '%Y-%m-%dT%H:%M')
    except ValueError:
        raise ValueError(f"The 'working_datetime' must be in 'YYYY-MM-DD HH:MM' format. Current value: {working_datetime_value}")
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

def save_visual_data_to_db(form_dict, material_list):
    visual_data = {
        "files": form_dict.get("files", None),
        "comment": form_dict.get("comment", ""),
        "datetime_id":save_datetime_to_db(form_dict.get("working_datetime")),
        "user_id": get_current_user_id(),
        material_list[1]: form_dict.get("material_id"),
        "station_id": form_dict.get("station"),
        "temp_humi_dewid": save_temp_humi_dew_to_db({
            "temperature": form_dict.get("temp", 0.0),
            "dew_point": form_dict.get("dew_point", 0.0),
            "humidity": form_dict.get("humidity", 0.0)
        })
    }
    print(visual_data["temp_humi_dewid"])
    print(save_datetime_to_db(form_dict.get("working_datetime")))
    valid_fields = {column.name for column in material_list[3].__table__.columns}
    print(valid_fields)
    if material_list[1] not in valid_fields:
        raise ValueError(f"Invalid field name '{material_list[1]}' for table {material_list[3].__name__}")
    filtered_data = {k: v for k, v in visual_data.items() if k in valid_fields}
    visual_record = material_list[3](**filtered_data)

    try:
        db.session.add(visual_record)
        db.session.commit()
        return visual_record
    except Exception as e:
        db.session.rollback()
        raise e

def save_kapton_data(data_dict):
    datetime_id = save_datetime_to_db(data_dict.get("working_datetime"))
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    user_id = get_current_user_id() 
    kapton_record = KaptonGluingTable(
    cooling_point=data_dict.get("cooling_points").replace(" ", ""),  # Fix space issue
    files=data_dict.get("files", None),
    comment=data_dict.get("comment", ""),
    glue_part_A_id=int(data_dict.get("part_A_batch_no")),  # Convert to int
    glue_part_B_id=int(data_dict.get("part_B_batch_no")),  # Convert to int
    glue_prepared_at=data_dict.get("glue_prepared_at"),
    date_time_id=datetime_id,  # Ensure this is correctly set
    user_id=user_id,  # Ensure this is correctly set
    temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
    sensor_id=int(data_dict.get("sensor_id")),  # Convert to int
    kapton_long_strips_id=int(data_dict.get("kapton_long_strips")),  # Convert to int
    kapton_short_strips_id=int(data_dict.get("kapton_short_strips")),  # Convert to int
    jig_id=int(data_dict.get("jig_no")),  # Convert to int
    station_id=int(data_dict.get("station_id"))  # Ensure correct type
    )
    try:
        db.session.add(kapton_record)
        db.session.commit()
        update_record(SensorTable,kapton_record.sensor_id,"sensor_type",data_dict.get("sensor_type"))
        return kapton_record
    except Exception as e:
        db.session.rollback()
        raise e
    
def save_sensor_hv_tail_bonding_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    
    date_time_id=save_datetime_to_db(data_dict.get("working_datetime"))
    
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
        userid=get_current_user_id()
    )
    db.session.add(sensor_hv_tail_bonding_record)
    db.session.commit()
            
def save_sensor_hv_tail_encapsulation_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    
    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))
    
    sensor_hv_tail_encapsulation_record = SensorHVTailEncapsulationTable(
        preparation_time=data_dict.get("preparation_time"),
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
        user_id=get_current_user_id()
    )
    db.session.add(sensor_hv_tail_encapsulation_record)
    db.session.commit()    
    
def save_hv_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    hv_record = HVTable(
        cooling_point=data_dict.get("cooling_points").replace(" ", ""),  # Fix space issue
        hv_csv=data_dict.get("hv_csv", None),
        optional_file=data_dict.get("image", None),  # Mapping 'image' to 'optional_file'
        comment=data_dict.get("comment", ""),
        datetime_id=save_datetime_to_db(data_dict.get("working_datetime")),  
        user_id=get_current_user_id() ,  
          
        station_id=int(data_dict.get("station_id")),  
        temp_humi_dewid=temp_humi_dew_id  
    )

    db.session.add(hv_record) 
    db.session.commit() 

def save_iv_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    iv_record = IVTable(
        cooling_point=data_dict.get("cooling_points").replace(" ", ""),  
        iv_csv=data_dict.get("iv_csv", None),
        optional_file=data_dict.get("image", None), 
        comment=data_dict.get("comment", ""),
        datetime_id=save_datetime_to_db(data_dict.get("working_datetime")),  
        user_id=get_current_user_id() ,  
        sensor_id=int(data_dict.get("sensor_id")),  
        station_id=int(data_dict.get("station_id")),  
        temp_humi_dewid=temp_humi_dew_id  
    )

    db.session.add(iv_record) 
    db.session.commit()  

def save_sens_gluing(data_dict):
    module_spacing = float(data_dict.get("module_spacing").replace("mm", ""))
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    sensor_gluing_record = SensorGluingTable(
        bare_module_id=data_dict.get("bare_module_id"),
        module_spacing=module_spacing,
        cooling_point=data_dict.get("cooling_points").replace(" ", ""),
        files=data_dict.get("files", None),
        comment=data_dict.get("comment", ""),
        bottom_sensor_id=int(data_dict.get("bottom_sensor_id")),  # Convert to int
        top_sensor_id=int(data_dict.get("top_sensor_id")),  # Convert to int
        mainbridgeid=int(data_dict.get("main_bridge_id")),  # Convert to int
        stumpbridge_id=int(data_dict.get("stump_bridge_id")),  # Convert to int
        jig_id=int(data_dict.get("jig_id")),  # Convert to int
        station_id=int(data_dict.get("station_id")),  # Convert to int
        glue_part_A_id=int(data_dict.get("part_A_batch_no")),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no")),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        datetimeid=save_datetime_to_db(data_dict.get("working_datetime")),  # Ensure this is correctly set
        user_id=get_current_user_id(),  # Ensure this is correctly set
        temp_humi_dewid=temp_humi_dew_id  # Ensure this is correctly set
    )

    db.session.add(sensor_gluing_record)  # Add record to session
    db.session.commit()  # Commit transaction

def save_needle_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    delta_x = float(data_dict.get("x_coordinate"))
    delta_y = float(data_dict.get("y_coordinate"))
    rotation = float(data_dict.get("del_theta"))

    needle_metrology_record = NeedleMetrologyTable(
        user_id=get_current_user_id(),  # Ensure this is correctly set
        delta_x=delta_x,
        delta_y=delta_y,
        rotation=rotation,
        data_file=data_dict.get("csv_excel", None),  # Store CSV/Excel file path
        image=data_dict.get("image", None),
        comment=data_dict.get("comment", ""),
        datetime_id=save_datetime_to_db(data_dict.get("working_datetime")),  # Ensure this is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure this is correctly set
        sensor_gluing_id=int(data_dict.get("bare_module_id")),  # Convert to int
        jig_id=1,  # Convert to int if available
        station_id=int(data_dict.get("station_id")),  # Convert to int
    )

    db.session.add(needle_metrology_record)  # Add to session
    db.session.commit()  # Commit transaction

def save_skeleton_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    skeleton_test_record = SkeletonTestTable( 
        skeleton_id=data_dict.get("skeleton_id"),
        upload_img=data_dict.get("file", None),  # Map file → upload_img
        comment=data_dict.get("comment", ""),
        feh_idL=int(data_dict.get("FEH_L")),
        feh_idR=int(data_dict.get("FEH_R")),
        seh_id=int(data_dict.get("SEH")),
        vtrxid=int(data_dict.get("VTRx")),
        groundebalancer_id=int(data_dict.get("ground_balancer_id")),
        station_id=int(data_dict.get('station_id')),
        jigid=1,
        datetimeid=save_datetime_to_db(data_dict.get("working_datetime")),  # Ensure this is correctly set
        temp_humi_id=temp_humi_dew_id,  # Ensure this is correctly set
        userid=get_current_user_id() # Ensure this is correctly set
    )
    update_record(FEHTable,int(data_dict.get("FEH_L")),"feh_type","LEFT")
    update_record(FEHTable,int(data_dict.get("FEH_R")),"feh_type","RIGHT")
    db.session.add(skeleton_test_record)  # Add to session
    db.session.commit()

def save_hybrid_gluing_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    hybrid_gluing_record = HybridGluingTable(
        files=data_dict.get("files", None),
        comment=data_dict.get("comment", ""),
        module_id=data_dict.get("module_id"),  # If module_id should be bare_module_id
        sensorgluing_id=data_dict.get("bare_module_id"),
        skeletontest_id=data_dict.get("skeleton_id"),
        glue_part_A_id=int(data_dict.get("part_A_batch_no", 0)),  # Convert to int
        glue_part_B_id=int(data_dict.get("part_B_batch_no", 0)),  # Convert to int
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        station_id=int(data_dict.get("station_id")),
        jig_id =1, # not included in forms 
        datetimeid=save_datetime_to_db(data_dict.get("working_datetime")),  # Ensure datetime_id is correctly set
        temp_humi_dew_id=temp_humi_dew_id,  # Ensure tempid is correctly set
        userid=get_current_user_id() # Ensure userid is correctly set
    )

    db.session.add(hybrid_gluing_record)  # Add to session
    db.session.commit()  # Commit transaction

def save_module_encapsulation_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))

    # Create a new database entry for Module Encapsulation
    module_encapsulation_record = ModuleEncapsulationTable(
        glue_part_A_id=int(data_dict.get("glue_a")),
        glue_part_B_id=int(data_dict.get("glue_b")),
        glue_prepared_at=data_dict.get("glue_prepared_at"),
        preparation_time = float(data_dict.get("glue_preparation_time", 0)),
        comment=data_dict.get("comment", ""),
        files =data_dict.get("files", None),
        date_time_id=save_datetime_to_db(data_dict.get("working_datetime")),
        user_id=get_current_user_id(),
        temp_humi_dew_id=temp_humi_dew_id,
        hybrid_gluing_id=int(data_dict['module_id']),
        jig_id=int(data_dict.get("jig", 0)),
        station_id=int(data_dict.get("station", 0))
    )

    # Add to session and commit
    db.session.add(module_encapsulation_record)
    db.session.commit()  # Commit transaction

def save_pull_test_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))

    pull_test_record = PullTestTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        module_id=int(data_dict.get("module_id")),
        station_id=int(data_dict.get("station_name")),
        jig_id=int(data_dict.get("jig_name")),
        comment=data_dict.get("comment"),
        image=data_dict.get("img"),
        quadrant=data_dict.get("quadrant"),
        excel_file=data_dict.get("excel_file"),
        user_id=get_current_user_id()
    )

    # Add to session and commit
    db.session.add(pull_test_record)
    db.session.commit()  # Commit transaction

def save_sensor_hv_tail_pull_test_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))

    pull_test_record = SensorHVTailPullTestTable(
        temp_humi_dew_id=temp_humi_dew_id,
        date_time_id=date_time_id,
        module_id=int(data_dict.get("module_id")),
        station_id=int(data_dict.get("station_name")),
        jig_id=int(data_dict.get("jig_name")),
        comment=data_dict.get("comment"),
        files=data_dict.get("files"),
        excel_file=data_dict.get("excel_file"),
        user_id=get_current_user_id()
    )

    # Add to session and commit
    db.session.add(pull_test_record)
    db.session.commit()  # Commit transaction

def save_wire_bonding_data(data_dict):
    # Save temperature, humidity, and dewpoint data
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temparature", 0.0),
        "dew_point": data_dict.get("dewpoint", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })

    date_time_id = save_datetime_to_db(data_dict.get("working_datetime"))

    wire_bonding_record = WireBondingTable(
            module_id=data_dict.get("module_id"),
            station_id=data_dict.get("station_name"),
            temp_humi_dew_id=temp_humi_dew_id,
            date_time_id=date_time_id,
            comment=data_dict.get("comment"),
            image=data_dict.get("img_url"),
            user_id=get_current_user_id()
    )

    db.session.add(wire_bonding_record)
    db.session.commit()

def save_noise_GIPHT_data(data_dict):
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": data_dict.get("temp", 0.0),
        "dew_point": data_dict.get("dew_point", 0.0),
        "humidity": data_dict.get("humidity", 0.0)
    })
    noise_test_GIPHIT_record = NoiseTestGIPHTTable(
       aldrino_file=data_dict.get("aldrino_file", None),
        hv_file=data_dict.get("hv_file", None),
        lv_file=data_dict.get("lv_file", None),
        iv_file=data_dict.get("iv_file", None),
        root_file=data_dict.get("root_file", None),
        comment=data_dict.get("comment", ""),
        datetimeid=save_datetime_to_db(data_dict.get("working_datetime")),
        user_id=get_current_user_id(), 
        temp_humi_dew_id=temp_humi_dew_id,
        hybrid_gluing_id=int(data_dict.get("module_id", 0)),
        station_id=int(data_dict.get("station_id", 0))
    )
    db.session.add(noise_test_GIPHIT_record)
    db.session.commit()  

def save_station_to_db(form_dict):
            station_data = {
    "station_name": form_dict["station_name"],
    "station_location": form_dict["station_location"],
    "remarks": form_dict["station_remarks"],
    "img_path": form_dict["station_img"],
    "iteration_number": form_dict["station_iteration_number"],
    "operator_id": get_current_user_id() # Example user ID
}
            valid_fields = {column.name for column in StationTable.__table__.columns}
            filtered_data = {k: v for k, v in station_data.items() if k in valid_fields}
            station_record = StationTable(**filtered_data)
            
            try:
                db.session.add(station_record)
                db.session.commit()
                return station_record
            except Exception as e:
                db.session.rollback()
                raise e

def save_material_receiving_data_to_db(form_data_dict):
    received_datetime_value = form_data_dict["common_data"].get("date")
    if received_datetime_value:
        try:
            received_datetime_value = datetime.datetime.strptime(received_datetime_value, '%Y-%m-%dT%H:%M')
        except ValueError:
            raise ValueError(f"The 'received_date' must be in 'YYYY-MM-DD HH:MM AM' format. Current input: {received_datetime_value}")
    else:
        raise ValueError("The 'received_date' field is required.")
    '''
    {"material_type": "Sensor", "common_data": {"received_from": "sdf", "date": "2025-02-12", "temperature": "23", "humidity": "23", "dew_point": "23", "station_name": "station_4", "material_comment": "dsfr", "files": "material_receiver.png"}, "material_data": {"material_ids": ["3er", "43", "lregejth"]}}    '''   
    material_data = {
        "received_from": form_data_dict["common_data"]["received_from"],
        "po_number": form_data_dict["common_data"]["po_number"],
        "material_name": form_data_dict["material_type"],
        "files": form_data_dict["common_data"]["files"],
        "comment": form_data_dict["common_data"]["material_comment"],
        "user_id": get_current_user_id(),  
        "datetime_id": save_datetime_to_db(form_data_dict["common_data"]["date"]), 
        "temp_humi_dew_id": save_temp_humi_dew_to_db({"temperature":form_data_dict["common_data"]["temperature"],"dew_point":form_data_dict["common_data"]["dew_point"],"humidity":form_data_dict["common_data"][ "humidity"]}), 
        "station_id": form_data_dict["common_data"]["station_id"],  
        
    }
    print(material_data)
    valid_fields = {column.name for column in MaterialReceivingCommonTable.__table__.columns}
    filtered_data = {k: v for k, v in material_data.items() if k in valid_fields}
    material_record = MaterialReceivingCommonTable(**filtered_data)
    try:
        db.session.add(material_record)
        db.session.commit()
        material_common_id = material_record.id
        materials =None
        if form_data_dict["material_type"]=="Sensor":
            materials = [SensorTable(sensor_id=sensor_id,sensor_type=None,material_receiver_common_id=material_common_id) for sensor_id in form_data_dict["material_data"]["material_ids"]]
  

        elif form_data_dict["material_type"] == "FEH":
            materials = [
                FEHTable(
                    feh_id=feh_id,feh_type =None,
                    material_receiver_common_id=material_common_id
                ) 
                for feh_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "SEH":
            materials = [
                SEHTable(
                    seh_id=seh_id,
                    material_receiver_common_id=material_common_id
                ) 
                for seh_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Main Bridge":
            materials = [
                MainBridgeTable(
                    main_bridge_id=bridge_id,
                    material_receiver_common_id=material_common_id
                ) 
                for bridge_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Stump Bridge":
            materials = [
                StumpBridgeTable(
                    stump_bridge_id=stump_id,
                    material_receiver_common_id=material_common_id
                ) 
                for stump_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Kapton Strips":
            materials = [
                KaptonStripsTable(
                    kapton_id=kapton_id,
                    material_receiver_common_id=material_common_id
                ) 
                for kapton_id in form_data_dict["material_data"]["material_ids"]
            ]

        elif form_data_dict["material_type"] == "Glue":
            materials = [
                GlueTable(
                    glue_batch_id=glue_id,
                    expiry_date=datetime.datetime.strptime(expiry_date, "%Y-%m-%d").date(),
                    material_receiver_common_id=material_common_id
                ) 
                for glue_id, expiry_date in zip(
                    form_data_dict["material_data"]["material_ids"], 
                    form_data_dict["material_data"]["expiry_dates"]
                )
            ]

        elif form_data_dict["material_type"] == "Bond Wire":
            materials = [
                BondWireTable(
                    expiry_date=datetime.datetime.strptime(expiry_date, "%Y-%m-%d").date(),
                    spool_id=spool_id,
                    material_receiver_common_id=material_common_id
                )
                for  spool_id, expiry_date in zip(
                    form_data_dict["material_data"]["material_ids"],
                    form_data_dict["material_data"]["expiry_dates"],
                )
            ]

        elif form_data_dict["material_type"] == "Wire Bonder Wedge Tool":
            materials = [
                WireBonderWedgeToolTable(
                    wedge_tool_id=wedge_tool_id,
                    material_receiver_common_id=material_common_id
                )
                for wedge_tool_id in form_data_dict["material_data"]["material_ids"]
            ]
        elif form_data_dict["material_type"] == "Jig":
            materials = [
                JigTable(
                    name=jig_name,
                    material_receiver_common_id=material_common_id,
                    user_id = get_current_user_id()
                ) 
                for jig_name in  form_data_dict["material_data"]["material_ids"]
            ]
        elif form_data_dict["material_type"] == "VTRx":
            materials = [
                VTRxTable(
                    vt_rx_id=vt_rx_id,
                    material_receiver_common_id=material_common_id
                ) 
                for vt_rx_id in  form_data_dict["material_data"]["material_ids"]
            ]
        elif form_data_dict["material_type"] == "Ground Balancer":
            materials = [
                GroundBalancerTable(
                    ground_balancer_id=ground_balancer_id,
                    material_receiver_common_id=material_common_id
                ) 
                for ground_balancer_id in  form_data_dict["material_data"]["material_ids"]
            ]
        elif form_data_dict["material_type"] == "Other":
            materials = [
                OtherTable(
                    material_id=other_id,
                    material_receiver_common_id=material_common_id
                ) 
                for other_id in form_data_dict["material_data"]["material_ids"]
            ]

        else:
            print("Unknown material type")

        if materials:
            db.session.add_all(materials)
            db.session.commit()
            print("Materials added")
    except Exception as e:
        db.session.rollback()
        raise e

def save_burnin_test_data(data_dict):
    working_datetime = data_dict.get("workingDate")
    if not working_datetime:
        raise ValueError("Working date is required!")
    temp_humi_dew_id = save_temp_humi_dew_to_db({
        "temperature": float(data_dict.get("temperature", 0.0)),
        "dew_point": float(data_dict.get("dewPoint", 0.0)),
        "humidity": float(data_dict.get("humidity", 0.0))
    })

    date_time_id = save_datetime_to_db(working_datetime)

    module_id = int(data_dict["module_id"][0]) if isinstance(data_dict["module_id"], list) else int(data_dict["module_id"])

    # Create a new BurninTestTable record
    burnin_test_record = BurninTestTable(
        tracker_monitor_root_file=data_dict.get("tracker_monitor_root_file", None),
        tracker_root_file=data_dict.get("tracker_root_file", None),
        press_supply_root_file=data_dict.get("press_supply_root_file", None),
        burnin_box_root_file=data_dict.get("burnnin_box_root_file", None),
        comment=data_dict.get("comment", ""),
        all_module = str(data_dict["module_id"]),
        userid=get_current_user_id(),  # Function to fetch current user ID
        date_time_id=date_time_id,
        temp_humi_dew_id=temp_humi_dew_id,
        hybri_gluing_id=module_id,  # Hybrid gluing foreign key
        station_id=int(data_dict.get("station_name", 0))  # Convert station name to ID
    )

    # Add to session and commit
    db.session.add(burnin_test_record)
    db.session.commit()

    return burnin_test_record

def update_record(model, primary_id, field_name, new_value):
    try:
        record = db.session.get(model, primary_id) 
        if not record:
            return None  
        if not hasattr(record, field_name):
            raise AttributeError(f"Field '{field_name}' does not exist in {model.__name__}")
        
        setattr(record, field_name, new_value)  
        db.session.commit()  
        return record
    except Exception as e:
        db.session.rollback()
        raise e  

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
    app.run(host='0.0.0.0', port=port, debug=True)
