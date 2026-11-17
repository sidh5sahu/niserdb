"""Password validation and hashing helpers for user management scripts."""

def password_checks(name, username, plain_password, plain_password2):
    """Validate a plaintext password and return its pbkdf2 hash.

    Enforces the password rules used by the user management CLI scripts:
    both entries must match, the password must be at least 15 characters
    long, and it must not contain the user's name (any whitespace-separated
    part longer than 2 characters) or the username.

    The hash uses the ``pbkdf2:sha256`` method with an 8-byte salt,
    matching the Werkzeug format stored in ``UserTable.password``.

    Args:
        name: Full human name of the user; used for the "password must not
            contain the name" rule.
        username: Login name; also checked against the password.
        plain_password: The password as typed. Never stored.
        plain_password2: Confirmation of ``plain_password``.

    Returns:
        A tuple ``(name, username, hashed_password)`` where ``username`` is
        stripped, lowercased and with internal whitespace removed. Returns
        ``None`` (after printing the reason to stdout) when the passwords do
        not match, the password is shorter than 15 characters, or it
        contains the name or username.
    """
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
