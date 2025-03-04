import datetime
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash
from main import app  # Import `app`, `db`, and `User` from `main.py`
from database_table_workflow_form import db, UserTable

def add_user(username, plain_password, name):
    # Generate a hashed password
    hashed_password = generate_password_hash(plain_password, method='pbkdf2:sha256', salt_length=8)

    # Create a new User instance
    user_data = {
        "username": username,
        "password": hashed_password,
        "name": name,
        "created_at": datetime.datetime.utcnow(),
        "is_active": True
    }

    # Add and commit the new user to the database within an application context
    try:
        with app.app_context():  # Add this line to establish an application context
            with db.session.begin():
                db.session.add(UserTable(**user_data))
        print(f"User '{username}' added successfully.")
    except IntegrityError as e:
           print(f"Integrity error: {str(e)} - This could be a duplicate username or some constraint violation.")
    except Exception as e:
        print(f"An unexpected error occurred: {str(e)}")

# Get user details from terminal input
if __name__ == "__main__":
    username = input("Enter the username: ")
    password = input("Enter the password: ")
    name = input("Enter the name: ")

    add_user(username, password, name)
