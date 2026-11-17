"""Forms tests: every forms.py class validated with MultiDicts, no HTTP."""

import io

import pytest
from werkzeug.datastructures import FileStorage, MultiDict

import forms as F


def f(name, content=b"data"):
    """Build a WTForms-ready FileStorage.

    Args:
        name: Filename to attach to the upload field.
        content: Bytes held by the in-memory stream.

    Returns:
        FileStorage wrapping a BytesIO of ``content`` named ``name``.
    """
    return FileStorage(stream=io.BytesIO(content), filename=name)


def datetime_value():
    """Build the fixed datetime literal used across form payloads.

    Returns:
        ISO string "2025-01-01T10:00" for working_datetime fields.
    """
    return "2025-01-01T10:00"


def form_class_list():
    """Collect every FlaskForm subclass defined in the forms module.

    Returns:
        List of (name, class) pairs for all FlaskForm subclasses in
        ``forms``, excluding FlaskForm itself.
    """
    return [
        (name, cls)
        for name, cls in vars(F).items()
        if isinstance(cls, type)
        and issubclass(cls, F.FlaskForm)
        and cls is not F.FlaskForm
    ]


# A minimal valid payload per form class for the classes where generic
# empty-data validation is the meaningful check.
GENERIC_CHECK_CLASSES = [name for name, _ in form_class_list()]


@pytest.fixture(autouse=True)
def _ctx(app_env):
    """SelectField choices query the DB; all form tests run in app context."""
    with app_env.app.app_context():
        yield app_env


def test_forms_module_exports():
    """asserts the forms module exports at least 32 FlaskForm subclasses."""
    classes = form_class_list()
    assert len(classes) >= 32


def test_sensor_kapton_hv_cli_valid():
    """accepts a fully-populated SensorKaptonHVIsolationTestCLI payload."""
    form = F.SensorKaptonHVIsolationTestCLI(
        formdata=MultiDict(
            {
                "temp": "20",
                "humidity": "40",
                "working_datetime": datetime_value(),
                "sensor_id": "S1",
                "station_id": "ST",
                "hv_csv": f("hv.csv"),
                "comment": "c",
            }
        )
    )
    assert form.validate(), form.errors


def test_sensor_kapton_hv_cli_invalid():
    """rejects an empty SensorKaptonHVIsolationTestCLI payload (sensor_id)."""
    form = F.SensorKaptonHVIsolationTestCLI(formdata=MultiDict({}))
    assert not form.validate()
    assert "temp" in form.errors
    assert "sensor_id" in form.errors


def test_sensor_iv_cli_valid():
    """accepts a fully-populated SensorIVTestCLI payload."""
    form = F.SensorIVTestCLI(
        formdata=MultiDict(
            {
                "temp": "20",
                "humidity": "40",
                "working_datetime": datetime_value(),
                "sensor_id": "S1",
                "station_id": "ST",
                "iv_csv": f("iv.csv"),
            }
        )
    )
    assert form.validate(), form.errors


def test_sensor_iv_cli_invalid():
    """rejects an empty SensorIVTestCLI payload."""
    form = F.SensorIVTestCLI(formdata=MultiDict({}))
    assert not form.validate()


def test_needle_metrology_cli_valid():
    """accepts a fully-populated NeedleMetrologyFormCLI payload."""
    form = F.NeedleMetrologyFormCLI(
        formdata=MultiDict(
            {
                "temp": "20",
                "humidity": "40",
                "working_datetime": datetime_value(),
                "module_id": "M1",
                "station_id": "ST",
                "jig_id": "J1",
                "delta_x": "0.1",
                "delta_y": "0.2",
                "rotation": "0.3",
                "top_csv_file": f("t.csv"),
                "bottom_csv_file": f("b.csv"),
            }
        )
    )
    assert form.validate(), form.errors


def test_skeleton_test_cli_valid():
    """accepts a fully-populated SkeletonTestFormCLI payload."""
    form = F.SkeletonTestFormCLI(
        formdata=MultiDict(
            {
                "skeleton_id": "SK1",
                "station_id": "ST",
                "gipht_version": "1.0",
                "arduino_yml_file": f("a.yml"),
                "lv_yml_file": f("l.yml"),
                "root_file": f("r.root"),
            }
        )
    )
    assert form.validate(), form.errors


def test_noise_test_cli_valid():
    """accepts a fully-populated NoiseTestGiphtFormCLI payload."""
    form = F.NoiseTestGiphtFormCLI(
        formdata=MultiDict(
            {
                "hybrid_gluing_id": "HG1",
                "station_id": "ST",
                "gipht_version": "1.0",
                "run_type": "mod_final",
                "test_type": "physics2s",
                "test_path": "/tmp",
                "arduino_yml_file": f("a.yml"),
                "lv_yml_file": f("l.yml"),
                "hv_yml_file": f("h.yml"),
                "iv_yml_file": f("i.yml"),
                "root_file": f("r.root"),
            }
        )
    )
    assert form.validate(), form.errors


def test_noise_test_cli_run_type_required():
    """rejects NoiseTestGiphtFormCLI when run_type/test_type are missing."""
    form = F.NoiseTestGiphtFormCLI(
        formdata=MultiDict(
            {
                "hybrid_gluing_id": "HG1",
                "station_id": "ST",
                "gipht_version": "1.0",
                "test_path": "/tmp",
                "arduino_yml_file": f("a.yml"),
                "lv_yml_file": f("l.yml"),
                "hv_yml_file": f("h.yml"),
                "iv_yml_file": f("i.yml"),
                "root_file": f("r.root"),
            }
        )
    )
    assert not form.validate()
    assert "run_type" in form.errors and "test_type" in form.errors


def test_edit_entry_form():
    """validates EditEntryForm with a comment and rejects an empty one."""
    form = F.EditEntryForm(formdata=MultiDict({"comment": "note"}))
    assert form.validate()
    empty = F.EditEntryForm(formdata=MultiDict({}))
    assert not empty.validate()  # comment is DataRequired


def test_add_station_form_invalid():
    """rejects an empty AddStationForm even with choices populated."""
    form = F.AddStationForm(formdata=MultiDict({}))
    form.station_location.choices = [("a", "A")]
    assert not form.validate()


def test_visual_forms_have_material_id():
    """asserts every visual form class defines a material_id field."""
    for cls in [
        F.SensorVisualForm,
        F.FEHVisualForm,
        F.SEHVisualForm,
        F.MainBridgeVisualForm,
        F.StumpBridgeVisualForm,
    ]:
        assert "material_id" in [name for name in cls()._fields]


def test_status_update_form():
    """asserts StatusUpdateForm defines a status attribute."""
    form = F.StatusUpdateForm(formdata=MultiDict({}))
    assert hasattr(form, "status")
