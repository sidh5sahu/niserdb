# add_ivcvqc_table.py

from app import app
from flask_migrate import migrate, upgrade

with app.app_context():
    print("Creating migration...")
    migrate(message="Add IVCVQC table")

    print("Applying migration...")
    upgrade()

    print("Done.")
