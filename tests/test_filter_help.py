"""Hoverable filtering-help markers on forms and pipeline filters."""

import inspect
import re

import pytest
from flask_wtf import FlaskForm

import forms


def test_filter_help_keys_are_form_fields(app_env):
    """Every help entry names a real field and has a sentence tooltip."""
    with app_env.app.app_context():
        for _, cls in inspect.getmembers(forms, inspect.isclass):
            if not issubclass(cls, FlaskForm):
                continue
            help_by_field = getattr(cls, "filter_help", None)
            if not help_by_field:
                continue
            form = cls()
            for field_name, text in help_by_field.items():
                assert field_name in form._fields, f"{cls.__name__}.{field_name}"
                assert isinstance(text, str) and text
                assert text.endswith("."), f"{cls.__name__}.{field_name}"


def test_add_data_renders_filter_help_json(auth_client):
    """Kapton Gluing renders its tooltip map and marker styles."""
    body = auth_client.get("/add_data?workflow_name=Kapton Gluing").get_data(
        as_text=True
    )
    assert '"sensor_id": "Only valid, unused sensors' in body
    assert ".filter-help" in body
    assert "label.nextSibling" in body


def test_help_markers_follow_label_text(auth_client):
    """Static markers render after their filter label text."""
    module_body = auth_client.get("/module_pipeline").get_data(as_text=True)
    sensor_body = auth_client.get("/sensor_pipeline").get_data(as_text=True)
    skeleton_body = auth_client.get("/skeleton_pipeline").get_data(as_text=True)
    for body, label in (
        (module_body, "Module finalized"),
        (sensor_body, "Sensor not in module"),
        (skeleton_body, "Skeleton not in module"),
    ):
        assert re.search(
            rf"{re.escape(label)}\s*<span class=\"filter-help\"", body
        ), label


def test_burnin_module_help_markers(auth_client):
    """Both Burnin module cards and the station field carry help."""
    body = auth_client.get("/add_data?workflow_name=Burnin Test").get_data(as_text=True)
    module_help = 'data-tooltip="Only valid modules from Hybrid Gluing are listed."'
    station_help = (
        '"station_id": "Only stations whose name contains burnin are listed."'
    )
    assert body.count(module_help) == 2
    assert body.count(station_help) == 1


@pytest.mark.parametrize(
    "path, text",
    [
        (
            "/module_pipeline",
            "Show modules that have a Module Final entry.",
        ),
        (
            "/module_pipeline",
            "Show modules without a Module Final entry.",
        ),
        (
            "/module_pipeline",
            (
                "Show only modules with encapsulation in progress: not finalized "
                "and fewer than two sides encapsulated."
            ),
        ),
        (
            "/module_pipeline",
            "Show modules whose burn-in run has completed.",
        ),
        (
            "/module_pipeline",
            "Show modules whose burn-in run has not completed.",
        ),
        (
            "/module_pipeline",
            (
                "Show only modules with at least one workflow cell marked DCA "
                "upload pending."
            ),
        ),
        (
            "/module_pipeline",
            "Show modules recorded with a module carrier in Sensor Gluing.",
        ),
        (
            "/module_pipeline",
            "Show modules recorded without a module carrier in Sensor Gluing.",
        ),
        (
            "/sensor_pipeline",
            (
                "Show only sensors with at least one workflow cell marked DCA "
                "upload pending."
            ),
        ),
        (
            "/sensor_pipeline",
            "Show only sensors without a Sensor Gluing entry.",
        ),
        (
            "/sensor_pipeline",
            "Show sensors whose status is not Damaged, Bad or Not Usable.",
        ),
        (
            "/sensor_pipeline",
            "Show sensors whose status is Damaged, Bad or Not Usable.",
        ),
        (
            "/skeleton_pipeline",
            "Show only skeletons not linked to a module through Hybrid Gluing.",
        ),
        (
            "/skeleton_pipeline",
            (
                "Show skeletons whose Skeleton Preparation is not flagged as "
                "disassembled."
            ),
        ),
        (
            "/skeleton_pipeline",
            "Show skeletons flagged as disassembled in Skeleton Preparation.",
        ),
    ],
)
def test_pipeline_filter_help_markers(auth_client, path, text):
    """Each pipeline checkbox tooltip appears exactly once on its page."""
    body = auth_client.get(path).get_data(as_text=True)
    assert body.count(f'data-tooltip="{text}"') == 1
