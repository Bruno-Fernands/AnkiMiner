"""Admin commands, run inside the container: docker compose exec api ankiminer-admin <command>"""
import argparse
import secrets
from datetime import UTC, datetime

from sqlalchemy import select, update

from .db import SessionLocal
from .models import Invite, RefreshToken, User
from .security import INVITE_TTL, hash_password


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ankiminer-admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("invite", help=f"create an invite code (valid {INVITE_TTL.days} days, one use)")
    commands.add_parser("users", help="list the accounts")
    reset = commands.add_parser("reset-password", help="give a user a new random password and log them out")
    reset.add_argument("username")
    args = parser.parse_args(argv)

    with SessionLocal() as session:
        if args.command == "invite":
            code = secrets.token_urlsafe(9)
            session.add(Invite(code=code))
            session.commit()
            print(code)
        elif args.command == "users":
            for user in session.scalars(select(User).order_by(User.created_at)):
                print(f"{user.username}\t{user.created_at:%Y-%m-%d}")
        elif args.command == "reset-password":
            user = session.scalar(select(User).where(User.username == args.username.lower()))
            if user is None:
                raise SystemExit(f"no user {args.username!r}")
            password = secrets.token_urlsafe(12)
            user.password_hash = hash_password(password)
            session.execute(update(RefreshToken).where(RefreshToken.user_id == user.id,
                                                       RefreshToken.revoked_at.is_(None))
                            .values(revoked_at=datetime.now(UTC)))
            session.commit()
            print(f"new password for {user.username}: {password}")
