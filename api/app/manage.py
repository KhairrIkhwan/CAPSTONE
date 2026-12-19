"""Trusted operator commands. Run inside the API deployment."""

import argparse
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import Register, User, hasher
from .db import engine
from .models import Passage, Source
from .retrieval import index


def main():
    """Create a staff account or rebuild knowledge-search passages from the CLI."""
    cli = argparse.ArgumentParser()
    sub = cli.add_subparsers(dest="cmd", required=True)
    create = sub.add_parser("create-user")
    create.add_argument("role", choices=["super_admin", "admin"])
    create.add_argument("email")
    create.add_argument("name")
    sub.add_parser("reindex")
    args = cli.parse_args()
    with Session(engine) as db:
        if args.cmd == "create-user":
            data = Register(
                email=args.email,
                name=args.name,
                password=getpass("Password (8+ characters): "),
            )
            if db.scalar(select(User).filter_by(email=data.email.lower())):
                raise SystemExit("An account already exists for this address.")
            db.add(
                User(
                    email=data.email.lower(),
                    name=data.name,
                    role=args.role,
                    verified=True,
                    password_hash=hasher.hash(data.password),
                )
            )
        else:
            db.execute(delete(Passage))
            for source in db.scalars(select(Source)):
                index(db, source)
        db.commit()


if __name__ == "__main__":
    main()
