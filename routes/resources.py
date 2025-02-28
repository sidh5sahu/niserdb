import os
from flask import Blueprint, send_from_directory
from flask_login import login_required
from flask import current_app as app

# Create a Blueprint
resources_bp = Blueprint("resources", __name__)

def serve_resource(directory_name, filename):
    directory = os.path.join(app.config["UPLOADS"], directory_name)
    return send_from_directory(directory, filename)

@resources_bp.route('/station_resources/<filename>')
@login_required
def station_resources(filename):
    return serve_resource("station_resources", filename)

@resources_bp.route('/material_receiver_resources/<filename>')
@login_required
def material_receiver_resources(filename):
    return serve_resource("material_receiver_resources", filename)

@resources_bp.route('/kapton_gluing_resources/<filename>')
@login_required
def kapton_gluing_resources(filename):
    return serve_resource("kapton_gluing_resources", filename)

@resources_bp.route('/hv_form_resources/<filename>')
@login_required
def hv_form_resources(filename):
    return serve_resource("hv_form_resources", filename)

@resources_bp.route('/iv_form_resources/<filename>')
@login_required
def iv_form_resources(filename):
    return serve_resource("iv_form_resources", filename)

@resources_bp.route('/sensor_gluing_resources/<filename>')
@login_required
def sensor_gluing_resources(filename):
    return serve_resource("sensor_gluing_resources", filename)

@resources_bp.route('/needle_metrology_resources/<filename>')
@login_required
def needle_metrology_resources(filename):
    return serve_resource("needle_metrology_resources", filename)

@resources_bp.route('/skeleton_test_resources/<filename>')
@login_required
def skeleton_test_resources(filename):
    return serve_resource("skeleton_test_resources", filename)

@resources_bp.route('/hybrid_gluing_resources/<filename>')
@login_required
def hybrid_gluing_resources(filename):
    return serve_resource("hybrid_gluing_resources", filename)

@resources_bp.route('/module_encapsulation_resources/<filename>')
@login_required
def module_encapsulation_resources(filename):
    return serve_resource("module_encapsulation_resources", filename)

@resources_bp.route('/bondwire_resources/<filename>')
@login_required
def bondwire_resources(filename):
    return serve_resource("bondwire_resources", filename)

@resources_bp.route('/noise_test_resources/<filename>')
@login_required
def noise_test_resources(filename):
    return serve_resource("noise_test_resources", filename)

@resources_bp.route('/burnin_test_resources/<filename>')
@login_required
def burnin_test_resources(filename):
    return serve_resource("burnin_test_resources", filename)
