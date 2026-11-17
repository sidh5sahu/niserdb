"""CLI tool that resets an existing user's password in the tracker database.

Run as ``python -m utilities.reset_password``; it prompts on the terminal
for the username and the new password, validates the password via
:func:`utilities.password_utils.password_checks` (using the name already
stored in ``UserTable``) and updates the user's password hash. Note that
the update also re-activates the account (``is_active = True``).
"""

import datetime
from sqlalchemy.exc import IntegrityError
from app import app  # Import `app`, `db`, and `User` from `main.py`
from database_tables import db, UserTable
from getpass import getpass
from utilities.password_utils import password_checks

def reset_password(username, plain_password, plain_password2):
    """Reset the password of an existing user and commit the update.

    Looks up the user's stored name first (the "password must not contain
    the name" rule applies to it), then validates the new password and
    updates ``UserTable.password`` with its pbkdf2 hash. The update also
    sets ``is_active = True``, re-activating a deactivated account.

    Side effects: the update runs inside ``db.session.begin()`` within a
    fresh application context and commits (or rolls back) before
    returning, so the caller never commits. If ``password_checks`` rejects
    the new password it returns ``None`` (reason printed by
    ``password_checks``) and this function returns without writing.
    An unknown username prints ``User '<username>' not found.`` and
    returns.

    Args:
        username: Login name of the user whose password is reset; matched
            case-sensitively against ``UserTable.username``.
        plain_password: New password as typed; only the hash is stored.
        plain_password2: Confirmation of ``plain_password``.

    Returns:
        None always. On validation failure or unknown username nothing is
        written and an error message is printed to stdout.
    """
    # fetch name from db
    with app.app_context():
        result = db.session.execute(
            db.select(UserTable).where(UserTable.username == username)
        )
        user_data = result.scalar()
        if user_data is None:
            print(f"User '{username}' not found.")
            return
        name = user_data.name

    result = password_checks(name, username, plain_password, plain_password2)
    if result is None:
        return None
    name, username, hashed_password = result
    # Create a new User instance
    user_data = {
        "password": hashed_password,
        "is_active": True
    }

    # Add and commit the new user to the database within an application context
    try:
        with app.app_context():  # Add this line to establish an application context
            # update entries for user
            with db.session.begin():
                db.session.query(UserTable).filter(UserTable.username == username).update(user_data)
            print(f"Password updated for '{username}' successfully.")
    except IntegrityError as e:
        print(f"Integrity error: {str(e)} - This could be a duplicate username or some constraint violation.")
    except Exception as e:
        print(f"An unexpected error occurred: {str(e)}")

# Get user details from terminal input
if __name__ == "__main__":
    username = input("Enter the username: ")
    print("Recommendation: Password must be at least 15 characters long and cannot contain name or username.")
    # don't show password2, show as *
    password = input("Enter the password: ")
    password2 = getpass("Re-enter the password (no-echo): ")

    reset_password(username, password, password2)
