"""CLI tool that creates a new user row in the tracker database.

Run as ``python -m utilities.add_user`` (or from the repo root with the
Flask import path available); it prompts on the terminal for the new
user's name, username, and password, validates them via
:func:`utilities.password_utils.password_checks` and inserts a
``UserTable`` row. Importing :mod:`app` pulls in the whole Flask
application, so the database URI configured in ``app.py`` is in effect.
"""

import datetime
from sqlalchemy.exc import IntegrityError
from app import app  # Import `app`, `db`, and `User` from `main.py`
from database_tables import db, UserTable
from getpass import getpass
from utilities.password_utils import password_checks

def add_user(name, username, plain_password, plain_password2):
    """Create a new user row in ``UserTable`` and commit it.

    The row is inserted and committed inside ``db.session.begin()`` within
    a fresh application context; the transaction is committed or rolled
    back before returning, so the caller never commits.

    If ``password_checks`` rejects the password it returns ``None``; the
    reason is printed by ``password_checks`` itself and no database
    write happens.

    Args:
        name: Full human name of the new user.
        username: Login name; stored lowercased and whitespace-free as
            returned by ``password_checks``.
        plain_password: Password as typed; only the pbkdf2 hash is stored.
        plain_password2: Confirmation of ``plain_password``.

    Returns:
        None. Prints a success message, or the error text for
        ``IntegrityError`` (e.g. duplicate username) or unexpected
        exceptions, and swallows them.

    Returns:
        None when the password fails validation (``password_checks``
        already printed the reason); the success path prints and returns
        None, and exception paths print and swallow the error.
    """
    result = password_checks(name, username, plain_password, plain_password2)
    if result is None:
        return None
    name, username, hashed_password = result
    # Create a new User instance
    user_data = {
        "username": username,
        "password": hashed_password,
        "name": name,
        "created_at": datetime.datetime.now(),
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
    name = input("Enter the name: ")
    username = input("Enter the username: ")
    print("Recommendation: Password must be at least 15 characters long and cannot contain name or username.")
    # don't show password2, show as *
    password = input("Enter the password: ")
    password2 = getpass("Re-enter the password (no-echo): ")


    add_user(name, username, password, password2)
