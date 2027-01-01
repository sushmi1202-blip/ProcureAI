"""Explicit, interactive provisioning for a dedicated deployment demo database."""
import argparse
from getpass import getpass

from app.config import settings
from app.database import engine
from scripts.seed_demo_accounts import seed_accounts
from scripts.seed_demo_data import seed_demo_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-demo-database", action="store_true", required=True,
                        help="Confirm this is a dedicated fictional demo database")
    parser.parse_args()
    if settings.environment != "production" or engine.dialect.name != "postgresql":
        raise SystemExit("This command requires production settings and a dedicated PostgreSQL database.")
    password = getpass("Choose a private demo password (12–128 characters): ")
    if password != getpass("Confirm demo password: "):
        raise SystemExit("Passwords did not match.")
    try:
        count = seed_accounts(password, allow_production_demo=True)
        seed_demo_data(allow_production_demo=True)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
    print(f"Created {count} fictional demo accounts. Existing accounts were left unchanged.")


if __name__ == "__main__":
    main()
