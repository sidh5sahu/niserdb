from app import app
from utilities.save_dict_to_db import import_potato_data

with app.app_context():
    import_potato_data()