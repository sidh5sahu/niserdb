"""Forms tests: every forms.py class validated with MultiDicts, no HTTP."""

import io

import pytest
from werkzeug.datastructures import FileStorage, MultiDict

import forms as F


def f(name, content=b"data"):
    return FileStorage(stream=io.BytesIO(content), filename=name)


def datetime_value():
    return "2025-01-01T10:00"


def form_class_list():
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
    classes = form_class_list()
    assert len(classes) >= 35


def test_sensor_kapton_hv_cli_valid():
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
    form = F.SensorKaptonHVIsolationTestCLI(formdata=MultiDict({}))
    assert not form.validate()
    assert "temp" in form.errors
    assert "sensor_id" in form.errors


def test_sensor_iv_cli_valid():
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
    form = F.SensorIVTestCLI(formdata=MultiDict({}))
    assert not form.validate()


def test_needle_metrology_cli_valid():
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
    form = F.EditEntryForm(formdata=MultiDict({"comment": "note"}))
    assert form.validate()
    empty = F.EditEntryForm(formdata=MultiDict({}))
    assert not empty.validate()  # comment is DataRequired


def test_add_station_form_invalid():
    form = F.AddStationForm(formdata=MultiDict({}))
    form.station_location.choices = [("a", "A")]
    assert not form.validate()


def test_register_and_login_forms():
    reg = F.RegisterForm(
        formdata=MultiDict({"email": "e", "password": "p", "name": "n"})
    )
    assert reg.validate()
    login = F.LoginForm(formdata=MultiDict({"email": "e", "password": "p"}))
    assert login.validate()


def test_visual_forms_have_material_id():
    for cls in [
        F.SensorVisualForm,
        F.FEHVisualForm,
        F.SEHVisualForm,
        F.MainBridgeVisualForm,
        F.StumpBridgeVisualForm,
    ]:
        assert "material_id" in [name for name in cls()._fields]


def test_status_update_form():
    form = F.StatusUpdateForm(formdata=MultiDict({}))
    assert hasattr(form, "status")
