"""Coverage for the fix-campaign branches (DOCSTRING_ANSWERS round).

Covers: _resolve_model error path, Glue/Bond Wire length-mismatch guards,
password_checks mixed-case username rejection, and the add_user /
reset_password None-return paths.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import utilities.save_dict_to_db as sdb
from utilities.password_utils import password_checks


# ------------------ _resolve_model ------------------


def test_resolve_model_known_and_unknown():
    """_resolve_model maps a known name; unknown raises ValueError."""
    from database_tables import SensorTable

    assert sdb._resolve_model("SensorTable") is SensorTable
    with pytest.raises(ValueError, match="NoSuchTable"):
        sdb._resolve_model("NoSuchTable")



# ------------------ Glue / Bond Wire length guards ------------------


def _mr_dict(material_type, ids, expiries):
    """Build a material-receiving payload dict.

    Args:
        material_type: value for the material_type field.
        ids: list of material id strings.
        expiries: expiry-date strings aligned with ids.

    Returns:
        A material-receiving dict as save_material_receiving_data_to_db
        expects it.
    """
    return {
        "common_data": {
            "received_from": "CERN",
            "po_number": "PO-1",
            "date": "2026-01-01T10:00",
            "temperature": 20.0,
            "humidity": 40.0,
            "station_id": 1,
            "material_comment": "",
            "img_url": None,
            "files": None,
        },
        "material_type": material_type,
        "material_data": {"material_ids": ids, "expiry_dates": expiries},
    }


@pytest.mark.parametrize("material_type", ["Glue", "Bond Wire"])
def test_material_receiving_length_mismatch_raises(app_env, material_type, monkeypatch):
    """raises ValueError on a Glue/Bond Wire id-expiry count mismatch."""
    app_env.db.session.remove()
    monkeypatch.setattr(sdb, "get_current_user_id", lambda: 1)
    d = _mr_dict(material_type, ["A", "B"], ["2026-01-01"])
    with app_env.app.app_context():
        with pytest.raises(ValueError, match="count mismatch"):
            sdb.save_material_receiving_data_to_db(d)


# ------------------ password_checks case fix ------------------


def test_password_checks_mixed_case_username_rejected(capsys):
    """Uppercase username contained in a lowercase password is caught."""
    result = password_checks(
        "Alice Smith", "ASMITH", "asmithIsGreat1234", "asmithIsGreat1234"
    )
    assert result is None
    assert "name or username" in capsys.readouterr().out.lower()


# ------------------ add_user / reset_password None paths ------------------


def test_add_user_invalid_password_returns_none(app_env, capsys):
    """add_user returns None when the password fails checks."""
    import utilities.add_user as au

    with app_env.app.app_context():
        out = au.add_user("New User", "newuser", "short", "short")
    assert out is None


def test_reset_password_invalid_password_returns_none(app_env, capsys):
    """reset_password returns None when the password fails checks."""
    import utilities.reset_password as rp
    from tests import factories as fac
    from database_tables import UserTable

    with app_env.app.app_context():
        fac.seed_user(app_env, username="pwbad")
        app_env.db.session.commit()
        app_env.db.session.expire_all()
        out = rp.reset_password("pwbad", "short", "short")
    assert out is None
    with app_env.app.app_context():
        row = app_env.db.session.query(UserTable).filter_by(username="pwbad").one()
        # unchanged: seeded hash differs from any 'short' password
        assert row.password != "short"
