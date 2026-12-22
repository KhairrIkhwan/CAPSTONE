"""Branded, accessible email with inline assets and a complete text alternative."""

import os
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from pathlib import Path

from .auth import origin


def mode():
    host = os.getenv("SMTP_HOST")
    if not host or not os.getenv("SMTP_FROM"):
        return "not configured"
    if host == "mailpit" and os.getenv("DEMO_MODE") == "true":
        return "Mailpit"
    return "SMTP"


def message(address, subject, title, body, button, path, plans=(), current=None):
    msg = EmailMessage()
    msg["From"] = os.environ["SMTP_FROM"]
    msg["To"] = address
    msg["Subject"] = subject
    url = origin + path
    text = [title, body]
    rows = []
    for p in plans:
        active = p.id == current
        detail = f"Up to {p.limit} subject{'s' if p.limit != 1 else ''}"
        price = f"RM {p.price:,}"
        text.append(
            f"{p.name}{' (current)' if active else ''} · {detail} · {price}/month"
        )
        rows.append(f"""<tr bgcolor="{"#eeebff" if active else "#f6f8fc"}">
        <td style="padding:15px 16px;border-bottom:4px solid white;border-radius:10px 0 0 10px">
        <strong>{escape(p.name)}</strong>{' <span style="color:#5940c7;font-size:12px"> · Current</span>' if active else ""}
        <br><span style="font-size:13px;color:#52607b">{detail}</span></td>
        <td align="right" style="padding:15px 16px;border-bottom:4px solid white;border-radius:0 10px 10px 0;white-space:nowrap">
        <strong style="font-size:18px;color:#4837ae">{price}</strong><br><span style="font-size:12px;color:#52607b">per month</span></td></tr>""")
    catalogue = ""
    if rows:
        catalogue = f"""<h2 style="font-size:17px;margin:24px 0 10px">Monthly tuition plans</h2>
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:15px">{"".join(rows)}</table>"""
    foot = "Sign in with your parent account. No payment is taken automatically."
    msg.set_content(
        "\n\n".join([*text, f"{button}\n{url}", foot, "EduFlow AI · Parent portal"])
    )
    msg.add_alternative(
        f"""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
    <body style="background:#eff1fa;margin:0;padding:22px 8px;color:#1c2143;font:16px/1.55 Arial,sans-serif">
    <table role="presentation" cellpadding="0" cellspacing="0" width="100%" align="center" style="max-width:580px;background:white;border-radius:22px;overflow:hidden;margin:auto">
    <tr><td style="background-color:#4735ae;background-image:linear-gradient(115deg,#2e246f,#6545dd);padding:26px 5%;color:#ffffff">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td style="color:white">
    <strong style="letter-spacing:-.5px;font-size:19px">EduFlow <span style="color:#91f4dc">AI</span></strong>
    <h1 style="font-size:26px;line-height:1.2;letter-spacing:-.6px;margin:14px 0 0">{escape(title)}</h1></td>
    <td width="28%" align="right"><img alt="" src="cid:milo@eduflow" width="118" style="display:block;max-width:100%;height:auto"></td></tr></table>
    </td></tr><tr><td style="padding:26px 6%;overflow-wrap:anywhere">
    <div style="color:#414c67">{escape(body).replace(chr(10), "<br>")}</div>
    {catalogue}
    <div style="margin-top:24px;text-align:center;background:#533cce;border-radius:12px"><a style="display:block;padding:15px 10px;color:white;font-weight:bold;text-decoration:none" href="{escape(url)}">{escape(button)} &nbsp;→</a></div>
    <p style="font-size:13px;line-height:1.55;color:#5c6780;text-align:center;margin:16px 0 0">{foot}</p>
    </td></tr><tr><td align="center" style="font-size:12px;color:#64708c;padding:16px;border-top:1px solid #e7e9f4">EduFlow AI &nbsp; · &nbsp; Parent portal &nbsp; · &nbsp; Malaysia</td></tr></table>
    </body></html>""",
        subtype="html",
    )
    msg.get_payload()[-1].add_related(
        Path(__file__).with_name("milo.png").read_bytes(),
        maintype="image",
        subtype="png",
        cid="<milo@eduflow>",
        disposition="inline",
    )
    return msg


def send(address, *args, **kwargs):
    channel = mode()
    if channel == "not configured":
        return channel
    local = channel == "Mailpit"
    if not local and address.lower().endswith((".invalid", ".test", ".example")):
        return "demo address"
    test_recipient = os.getenv("SMTP_TEST_RECIPIENT", "").strip().lower()
    if not local and test_recipient and address.lower() != test_recipient:
        return "test filter"
    msg = message(address, *args, **kwargs)
    with smtplib.SMTP(
        os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=8
    ) as mail:
        if not local:
            mail.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                mail.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        mail.send_message(msg)
    return "sent"
