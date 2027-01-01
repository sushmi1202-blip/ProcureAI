from getpass import getpass

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Membership, User, Workspace
from app.services.auth_service import hash_password


DEMO_USERS = (
    ("Demo Admin", "admin@procureai.example", "admin"),
    ("Demo Buyer", "buyer@procureai.example", "buyer"),
    ("Demo Viewer", "viewer@procureai.example", "viewer"),
)


def seed_accounts(password: str, *, allow_production_demo: bool = False) -> int:
    if settings.environment != "development" and not allow_production_demo:
        raise RuntimeError("Demo accounts are only available in development.")
    if not 12 <= len(password) <= 128:
        raise ValueError("Use a password between 12 and 128 characters.")
    with SessionLocal.begin() as db:
        workspace = db.scalar(select(Workspace).where(Workspace.name == "ProcureAI Demo"))
        if workspace is None:
            workspace = Workspace(name="ProcureAI Demo")
            db.add(workspace)
            db.flush()
        created = 0
        for name, email, role in DEMO_USERS:
            if db.scalar(select(User).where(User.email == email)) is not None:
                continue
            user = User(name=name, email=email, password_hash=hash_password(password))
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=role))
            created += 1
        return created


def main():
    if settings.environment != "development":
        raise SystemExit("Demo account creation is disabled outside development.")
    password = getpass("Choose a demo password (12–128 characters): ")
    if password != getpass("Confirm demo password: "):
        raise SystemExit("Passwords did not match.")
    try:
        count = seed_accounts(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Created {count} fictional accounts. Existing accounts were left unchanged.")


if __name__ == "__main__":
    main()
