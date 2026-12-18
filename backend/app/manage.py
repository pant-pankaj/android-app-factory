"""Server-side account management for dashboard logins.

Run from the backend folder (next to .env) with the API's virtualenv:

    python -m app.manage create-user pankaj
    python -m app.manage set-password pankaj
    python -m app.manage disable-user pankaj
    python -m app.manage enable-user pankaj
    python -m app.manage list-users
"""
import argparse
import getpass
import re
import sys

from sqlalchemy import delete, func, select

from app import models  # noqa: F401 - registers ORM tables with Base
from app.database import Base, SessionLocal, engine
from app.models import User, UserSession
from app.passwords import MIN_PASSWORD_LENGTH, hash_password

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,64}$")


def _prompt_password() -> str:
    while True:
        first = getpass.getpass(f"New password (at least {MIN_PASSWORD_LENGTH} characters): ")
        if len(first) < MIN_PASSWORD_LENGTH:
            print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        if getpass.getpass("Repeat password: ") != first:
            print("Passwords did not match.")
            continue
        return first


def _find(db, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("create-user", "set-password", "disable-user", "enable-user"):
        sub.add_parser(name).add_argument("username")
    sub.add_parser("list-users")
    args = parser.parse_args(argv)

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if args.command == "list-users":
            for user in db.scalars(select(User).order_by(User.username)):
                status = "active" if user.is_active else "disabled"
                print(f"{user.username}\t{user.role}\t{status}\tlast login: {user.last_login_at or 'never'}")
            return 0

        user = _find(db, args.username)
        if args.command == "create-user":
            if not USERNAME_PATTERN.match(args.username):
                print("Username must be 3-64 characters: letters, digits, dot, dash or underscore.")
                return 1
            if user is not None:
                print(f"User {user.username} already exists. Use set-password to change the password.")
                return 1
            db.add(User(username=args.username, password_hash=hash_password(_prompt_password())))
            db.commit()
            print(f"Created admin user {args.username}.")
            return 0

        if user is None:
            print(f"No user named {args.username}.")
            return 1
        if args.command == "set-password":
            user.password_hash = hash_password(_prompt_password())
            message = f"Password changed for {user.username}. Existing sessions were signed out."
        else:
            user.is_active = args.command == "enable-user"
            message = f"{user.username} is now {'enabled' if user.is_active else 'disabled'}."
        if args.command != "enable-user":
            db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.commit()
        print(message)
        return 0


if __name__ == "__main__":
    sys.exit(main())
