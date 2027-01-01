"""Create the first ProcureAI administrator directly in an empty PostgreSQL database.

This is a one-time local CLI. It does not expose a public registration endpoint.
"""
import os
import re
from getpass import getpass
from sqlalchemy.engine import make_url


def main() -> None:
    database_url = getpass("Paste the rotated Neon PostgreSQL connection string (input hidden): ").strip()
    if not database_url.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
        raise SystemExit("A PostgreSQL connection string is required. No changes were made.")
    try:
        # Neon provides channel_binding=require, but it is not needed here.
        # Keep only the required SSL option to avoid malformed/duplicated pasted query values.
        parsed_url = make_url(database_url)
        if not parsed_url.host or not parsed_url.database:
            raise ValueError
        parsed_url = parsed_url.set(query={"sslmode": "require"})
        database_url = parsed_url.render_as_string(hide_password=False)
    except Exception:
        raise SystemExit("The connection string could not be read. Copy it again from Neon. No changes were made.") from None

    # Configure production settings before importing the application modules.
    os.environ["DATABASE_URL"] = database_url
    os.environ["ENVIRONMENT"] = "production"
    origins = '["https://procureai-irpo.netlify.app"]'
    os.environ["FRONTEND_ORIGINS"] = origins
    os.environ["AUTH_TRUSTED_ORIGINS"] = origins
    os.environ["COOKIE_SAMESITE"] = "lax"

    name = input("Administrator name: ").strip()
    email = input("Administrator email: ").strip().lower()
    if not name or len(name) > 120:
        raise SystemExit("Enter a name between 1 and 120 characters. No changes were made.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
        raise SystemExit("Enter a valid email address. No changes were made.")

    password = getpass("Choose an administrator password (12–128 characters): ")
    confirmation = getpass("Confirm administrator password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match. No changes were made.")
    if not 12 <= len(password) <= 128:
        raise SystemExit("Password must be 12–128 characters. No changes were made.")

    from sqlalchemy import func, select
    from app.database import SessionLocal
    from app.models import Membership, User, Workspace
    from app.services.auth_service import hash_password

    try:
        with SessionLocal.begin() as db:
            existing_users = db.scalar(select(func.count()).select_from(User))
            if existing_users:
                raise SystemExit(
                    f"Setup stopped: the database already contains {existing_users} user(s). "
                    "No account was created. Ask for help before proceeding."
                )

            workspace = Workspace(name="ProcureAI")
            db.add(workspace)
            db.flush()

            admin = User(
                name=name,
                email=email,
                password_hash=hash_password(password),
                active=True,
            )
            db.add(admin)
            db.flush()
            db.add(Membership(user_id=admin.id, workspace_id=workspace.id, role="admin"))

        print(f"Administrator account created for {email}. You can now sign in.")
    finally:
        from app.database import engine
        engine.dispose()


if __name__ == "__main__":
    main()
