"""One-time local Gmail setup. No credentials in command arguments or logs."""

import os
import re
import smtplib
import ssl
import subprocess
import sys
import tempfile
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".env"
COMPOSE = ["docker", "compose", "-f", "compose.yaml"]
POLLING = """from pathlib import Path
print(sum(b'app.integrations' in p.read_bytes().split(b'\\0') for p in Path('/proc').glob('[0-9]*/cmdline')))"""
TEST = """import os
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import mailer
from app.models import Plan
from app.db import engine
assert os.environ["SMTP_HOST"] == "smtp.gmail.com"
with Session(engine) as db:
    plans = list(db.scalars(select(Plan).where(Plan.active).order_by(Plan.price)))
    result = mailer.send(os.environ["SMTP_USER"], "[TEST] EduFlow Gmail reminders",
        "Your Gmail reminders are ready", "This is a delivery test. Here are the monthly plans currently available. No payment is due.",
        "Open parent portal", "/", plans)
    if result != "sent":
        raise SystemExit(result)
"""


def compose(*args, script=None):
    return subprocess.run(
        [*COMPOSE, *args],
        cwd=ROOT,
        input=script,
        text=True,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()


def updated(content, values):
    for key, value in values.items():
        line = key + "=" + value
        pattern = rf"(?m)^{key}=.*$"
        if re.search(pattern, content):
            content = re.sub(pattern, line, content)
        else:
            content = content.rstrip("\n") + "\n" + line + "\n"
    return content


def save(content):
    # Write beside .env so a failed write cannot truncate other service keys.
    with tempfile.NamedTemporaryFile(
        "w", dir=ROOT, prefix=".env.", delete=False, encoding="utf-8"
    ) as tmp:
        tmp.write(content)
    try:
        os.replace(tmp.name, ENV)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run this setup in an interactive terminal.")
    original = ENV.read_text(encoding="utf-8")
    polling = int(compose("exec", "-T", "api", "python", "-c", POLLING)) > 0
    print("EduFlow | Gmail reminders")
    print("Enable Google 2-Step Verification, then create an app password for EduFlow.")
    print("https://myaccount.google.com/apppasswords")
    print("The app password will be stored in this project's private .env file.")
    print("Setup sends one test email with current plans to the sender's own Gmail.")
    address = input("Sender Gmail address: ").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.]*@gmail\.com", address):
        raise SystemExit("Enter a full Gmail address.")
    print(
        "Type ALL to enable reminders for all registered parents with real addresses."
    )
    print(
        "Press Enter to limit tuition emails to your own registered address for testing."
    )
    all_parents = input("Recipients [own address]: ").strip().upper() == "ALL"
    password = "".join(getpass("Google App Password (hidden, 16 characters): ").split())
    if not re.fullmatch(r"[a-zA-Z0-9]{16}", password):
        raise SystemExit("Use the 16-character Google App Password.")
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(address, password)
    if ENV.read_text(encoding="utf-8") != original:
        raise SystemExit("The settings changed during setup. Run this again.")
    save(
        updated(
            original,
            {
                "SMTP_HOST": "smtp.gmail.com",
                "SMTP_PORT": "587",
                "SMTP_FROM": address,
                "SMTP_USER": address,
                "SMTP_PASSWORD": password,
                "SMTP_TEST_RECIPIENT": "" if all_parents else address,
            },
        )
    )
    print("Gmail login verified. Applying settings...")
    compose("up", "-d", "--wait", "--force-recreate", "--no-deps", "api")
    if polling:
        compose("exec", "-d", "api", "python", "-m", "app.integrations")
    compose("exec", "-T", "api", "python", "-", script=TEST)
    print("Gmail accepted the test message. Check Inbox and Spam.")
    print(
        "Delivery enabled for",
        "all real parent addresses."
        if all_parents
        else address + " only. Run setup again to enable ALL.",
    )


if __name__ == "__main__":
    try:
        main()
    except smtplib.SMTPAuthenticationError:
        raise SystemExit(
            "Google rejected login. Check the address and create a fresh App Password."
        )
    except (OSError, smtplib.SMTPException, subprocess.CalledProcessError) as exc:
        raise SystemExit(
            f"Setup failed ({type(exc).__name__}). Check Docker, internet and Gmail settings."
        )
