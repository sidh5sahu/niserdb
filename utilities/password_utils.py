"""Password validation and hashing helpers for user management scripts."""

def password_checks(name, username, plain_password, plain_password2):
    from werkzeug.security import generate_password_hash
    if plain_password != plain_password2:
        print("Passwords do not match.")
        return

    # if password is less than 15 characters
    if len(plain_password) < 15:
        print("Password must be at least 15 characters long.")
        return

    # if password contains name, username
    name_parts = name.lower().strip().split(" ")
    name_parts = [n for n in name_parts if len(n) > 2]
    name_parts = name_parts + [username]
    if any(n in plain_password.lower() for n in name_parts):
        print("Password cannot contains name or username.")
        return

    # strip user, name lower, remove spaces
    username = username.strip().lower().replace(" ", "")

    # Generate a hashed password
    hashed_password = generate_password_hash(plain_password, method='pbkdf2:sha256', salt_length=8)
    return name, username, hashed_password
