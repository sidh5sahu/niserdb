import random
import click
from faker import Faker
from flask import Flask
from database_table_workflow_form import (
    db, UserTable, DateTimeTable, StationTable, TempHumiDewTable, VTRxTable, 
    GroundBalancerTable, FEHTable, SEHTable, SkeletonTable, SkeletonTestTable
)
from app import app  # Importing the Flask app to use its context

fake = Faker()

def generate_skeleton_data(n=10000):
    """Generate dummy data for SkeletonTable"""
    with app.app_context():
        users = [u.id for u in UserTable.query.all()]
        datetime_entries = [d.id for d in DateTimeTable.query.all()]
        vtrx_entries = [v.id for v in VTRxTable.query.all()]
        feh_entries = [f.id for f in FEHTable.query.all()]
        seh_entries = [s.id for s in SEHTable.query.all()]
        ground_balancers = [g.id for g in GroundBalancerTable.query.all()]

        entries = []
        for _ in range(n):
            entry = SkeletonTable(
                skeleton_id=f"SKELETON_{fake.uuid4()}",
                files=fake.file_path(depth=2, category='text'),
                comment=fake.sentence(),
                user_id=random.choice(users),
                datetime_id=random.choice(datetime_entries),
                temp_humi_id=random.randint(1, 50),  # Adjust as per actual table range
                vtrx_id=random.choice(vtrx_entries),
                carrier_id=random.randint(1, 50),
                bending_tool_seh_id=random.randint(1, 50),
                bending_tool_gb_id=random.randint(1, 50),
                ground_balancer_id=random.choice(ground_balancers),
                feh_R_id=random.choice(feh_entries),
                feh_L_id=random.choice(feh_entries),
                seh_id=random.choice(seh_entries)
            )
            entries.append(entry)

        db.session.bulk_save_objects(entries)
        db.session.commit()
        print(f"Inserted {n} dummy SkeletonTable entries.")

def generate_skeleton_test_data(n=10000):
    """Generate dummy data for SkeletonTestTable"""
    with app.app_context():
        users = [u.id for u in UserTable.query.all()]
        datetime_entries = [d.id for d in DateTimeTable.query.all()]
        stations = [s.id for s in StationTable.query.all()]
        skeleton_entries = [s.id for s in SkeletonTable.query.all()]

        entries = []
        for _ in range(n):
            entry = SkeletonTestTable(
                gipht_version=f"GIPHT_{random.randint(1, 10)}.0",
                lv_yml_file=fake.file_name(extension="yml"),
                arduino_yml_file=fake.file_name(extension="yml"),
                root_file=fake.file_name(extension="root"),
                files=fake.file_path(depth=2, category='text'),
                comment=fake.sentence(),
                user_id=random.choice(users),
                datetime_id=random.choice(datetime_entries),
                temp_humi_id=random.randint(1, 50),
                skeleton_id=random.choice(skeleton_entries),
                station_id=random.choice(stations)
            )
            entries.append(entry)

        db.session.bulk_save_objects(entries)
        db.session.commit()
        print(f"Inserted {n} dummy SkeletonTestTable entries.")

# Flask CLI command to run the script easily
@app.cli.command("generate-dummy-data")
@click.option("--count", default=10000, help="Number of dummy records to insert")
def generate_dummy_data(count):
    """Flask CLI command to insert dummy data"""
    generate_skeleton_data(count)
    generate_skeleton_test_data(count)
    click.echo(f"✅ Successfully inserted {count} dummy records into the database.")

if __name__ == "__main__":
    generate_dummy_data()
