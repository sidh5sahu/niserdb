"""Endpoints serving uploaded station resources.

This module defines the app's single registered blueprint, ``endpoints_bp``
(name ``endpoints``, no URL prefix), registered in ``app.py`` via
``app.register_blueprint(endpoints_bp)`` so its routes are served at their
literal URLs (e.g. ``/station_resources/<filename>``).

Domain: read-only file serving for per-station resource uploads. Each route
streams a single file from a station-specific subdirectory of the uploads root
``app.config["UPLOADS"]`` (``DATABASE/UPLOADS``). Every route requires an
authenticated user (``@login_required``); none of them query or modify the
database.
"""
import os
from flask import Blueprint, send_from_directory
from flask_login import login_required
from flask import current_app as app

# Create a Blueprint
endpoints_bp = Blueprint("endpoints", __name__)

def serve_resource(directory_name, filename):
    """Stream ``filename`` from an uploads subdirectory.

    Shared helper for the blueprint's routes: resolves
    ``app.config["UPLOADS"]/<directory_name>`` and serves ``filename`` from it
    via Flask's ``send_from_directory`` (which also rejects path traversal,
    e.g. ``../`` in ``filename``).

    Args:
        directory_name: Subdirectory of the uploads root holding the file.
        filename: Name of the file to serve, as captured from the URL.

    Returns:
        Flask response streaming the requested file; 404 if the file does
        not exist.
    """
    directory = os.path.join(app.config["UPLOADS"], directory_name)
    return send_from_directory(directory, filename)

@endpoints_bp.route('/station_resources/<filename>')
@login_required
def station_resources(filename):
    """GET /station_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Station Resources" workflow step from
    ``DATABASE/UPLOADS/station_resources/``. Read-only; no database access.
    Response: the file's contents with an appropriate content type, or 404
    if absent.
    """
    return serve_resource("station_resources", filename)

@endpoints_bp.route('/material_receiver_resources/<filename>')
@login_required
def material_receiver_resources(filename):
    """GET /material_receiver_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Material Receiver Resources" workflow
    step from ``DATABASE/UPLOADS/material_receiver_resources/``. Read-only;
    no database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("material_receiver_resources", filename)

@endpoints_bp.route('/kapton_gluing_resources/<filename>')
@login_required
def kapton_gluing_resources(filename):
    """GET /kapton_gluing_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Kapton Gluing Resources" workflow step
    from ``DATABASE/UPLOADS/kapton_gluing_resources/``. Read-only; no
    database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("kapton_gluing_resources", filename)

@endpoints_bp.route('/hv_form_resources/<filename>')
@login_required
def hv_form_resources(filename):
    """GET /hv_form_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "HV Form Resources" workflow step from
    ``DATABASE/UPLOADS/hv_form_resources/``. Read-only; no database access.
    Response: the file's contents, or 404 if absent.
    """
    return serve_resource("hv_form_resources", filename)

@endpoints_bp.route('/iv_form_resources/<filename>')
@login_required
def iv_form_resources(filename):
    """GET /iv_form_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "IV Form Resources" workflow step from
    ``DATABASE/UPLOADS/iv_form_resources/``. Read-only; no database access.
    Response: the file's contents, or 404 if absent.
    """
    return serve_resource("iv_form_resources", filename)

@endpoints_bp.route('/sensor_gluing_resources/<filename>')
@login_required
def sensor_gluing_resources(filename):
    """GET /sensor_gluing_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Sensor Gluing Resources" workflow step
    from ``DATABASE/UPLOADS/sensor_gluing_resources/``. Read-only; no
    database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("sensor_gluing_resources", filename)

@endpoints_bp.route('/needle_metrology_resources/<filename>')
@login_required
def needle_metrology_resources(filename):
    """GET /needle_metrology_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Needle Metrology Resources" workflow
    step from ``DATABASE/UPLOADS/needle_metrology_resources/``. Read-only;
    no database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("needle_metrology_resources", filename)

@endpoints_bp.route('/skeleton_test_resources/<filename>')
@login_required
def skeleton_test_resources(filename):
    """GET /skeleton_test_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Skeleton Test Resources" workflow step
    from ``DATABASE/UPLOADS/skeleton_test_resources/``. Read-only; no
    database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("skeleton_test_resources", filename)

@endpoints_bp.route('/hybrid_gluing_resources/<filename>')
@login_required
def hybrid_gluing_resources(filename):
    """GET /hybrid_gluing_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Hybrid Gluing Resources" workflow step
    from ``DATABASE/UPLOADS/hybrid_gluing_resources/``. Read-only; no
    database access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("hybrid_gluing_resources", filename)

@endpoints_bp.route('/module_encapsulation_resources/<filename>')
@login_required
def module_encapsulation_resources(filename):
    """GET /module_encapsulation_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Module Encapsulation Resources" workflow
    step from ``DATABASE/UPLOADS/module_encapsulation_resources/``.
    Read-only; no database access. Response: the file's contents, or 404 if
    absent.
    """
    return serve_resource("module_encapsulation_resources", filename)

@endpoints_bp.route('/bondwire_resources/<filename>')
@login_required
def bondwire_resources(filename):
    """GET /bondwire_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Bondwire Resources" workflow step from
    ``DATABASE/UPLOADS/bondwire_resources/``. Read-only; no database access.
    Response: the file's contents, or 404 if absent.
    """
    return serve_resource("bondwire_resources", filename)

@endpoints_bp.route('/noise_test_resources/<filename>')
@login_required
def noise_test_resources(filename):
    """GET /noise_test_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Noise Test Resources" workflow step from
    ``DATABASE/UPLOADS/noise_test_resources/``. Read-only; no database
    access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("noise_test_resources", filename)

@endpoints_bp.route('/burnin_test_resources/<filename>')
@login_required
def burnin_test_resources(filename):
    """GET /burnin_test_resources/<filename>

    Auth: ``@login_required`` (any authenticated user).

    Inputs: ``filename`` URL segment naming the file to serve.

    Serves a file uploaded for the "Burn-in Test Resources" workflow step
    from ``DATABASE/UPLOADS/burnin_test_resources/``. Read-only; no database
    access. Response: the file's contents, or 404 if absent.
    """
    return serve_resource("burnin_test_resources", filename)
