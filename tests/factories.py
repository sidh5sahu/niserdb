"""Shared factories: seed helpers used across route tests."""

from datetime import datetime

from werkzeug.security import generate_password_hash

from database_tables import (
    DateTimeTable,
    JigTable,
    MaterialReceivingCommonTable,
    SensorTable,
    StationTable,
    TempHumiDewTable,
    UserTable,
)


def seed_user(env, username="worker", is_active=True):
    u = UserTable(
        username=username,
        password=generate_password_hash("pw"),
        name=username.title(),
        is_active=is_active,
    )
    env.db.session.add(u)
    env.db.session.flush()
    return u


def seed_parents(env):
    """Common FK parents: user, datetime, temp-humi-dew, station."""
    u = seed_user(env)
    dt = DateTimeTable(working_datetime=datetime.now())
    thd = TempHumiDewTable(temperature=20.0, dew_point=10.0, humidity=50.0)
    env.db.session.add_all([dt, thd])
    env.db.session.flush()
    st = StationTable(
        station_name="probe_station_1",
        station_location="Lab",
        comment="",
        files="",
        is_active=True,
        valid=True,
        user_id=u.id,
        date_time_id=dt.id,
    )
    env.db.session.add(st)
    env.db.session.flush()
    mrc = MaterialReceivingCommonTable(
        received_from="CERN",
        material_name="stuff",
        user_id=u.id,
        date_time_id=dt.id,
        temp_humi_dew_id=thd.id,
        station_id=st.id,
    )
    env.db.session.add(mrc)
    env.db.session.flush()
    return {"user": u, "dt": dt, "thd": thd, "station": st, "mrc": mrc}


def seed_sensor(env, mrc_id, sensor_id="S-0001", used=False, valid=True):
    s = SensorTable(
        sensor_id=sensor_id,
        used=used,
        valid=valid,
        material_receiver_common_id=mrc_id,
    )
    env.db.session.add(s)
    env.db.session.flush()
    return s


def seed_jig(env, mrc_id, user_id, name="nmf_jig_1"):
    j = JigTable(
        name=name,
        material_receiver_common_id=mrc_id,
        user_id=user_id,
        valid=True,
    )
    env.db.session.add(j)
    env.db.session.flush()
    return j
