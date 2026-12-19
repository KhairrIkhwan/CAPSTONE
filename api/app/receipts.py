"""Render receipts from settled, server-owned payment records."""

from datetime import timezone
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PURPLE = colors.HexColor("#5140D6")
INK = colors.HexColor("#202438")
MUTED = colors.HexColor("#565E73")
PALE = colors.HexColor("#F3F2FC")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def render_receipt(enrolment, payment):
    """Build a PDF from the enrolment snapshot and its settled payment record."""
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=44,
        leftMargin=44,
        topMargin=44,
        bottomMargin=54,
        title="EduFlow AI Payment Receipt " + enrolment.reference,
        author="EduFlow AI",
    )
    snapshot = enrolment.snapshot
    paid_at = payment.paid_at
    if paid_at.tzinfo is None:
        paid_at = paid_at.replace(tzinfo=timezone.utc)
    paid_at = paid_at.astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
    amount = f"RM {payment.amount:,.2f}"
    channel = (
        "DEMO / SIMULATED PAYMENT"
        if payment.channel == "Demo"
        else "STRIPE SANDBOX / TEST PAYMENT"
    )

    def paragraph(value, size=10, bold=False, color=INK):
        """Escape plain text and apply the receipt's shared paragraph style."""
        style = ParagraphStyle(
            "Receipt",
            fontName="Helvetica-Bold" if bold else "Helvetica",
            fontSize=size,
            leading=size * 1.4,
            textColor=color,
            splitLongWords=True,
        )
        return Paragraph(escape(str(value)), style)

    def pair(label, value):
        """Format one receipt detail as a muted label and emphasized value."""
        return [paragraph(label, 9, color=MUTED), paragraph(value, 10, True)]

    def table(rows, widths, commands):
        """Create a consistently padded table with caller-supplied styling rules."""
        result = Table(rows, colWidths=widths, hAlign="LEFT")
        result.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    *commands,
                ]
            )
        )
        return result

    width = doc.width
    story = [
        paragraph("EduFlow AI", 24, True, PURPLE),
        paragraph("ONLINE TUITION SERVICES", 9, True, MUTED),
        Spacer(1, 20),
        paragraph("Payment receipt", 27, True),
        Spacer(1, 7),
        table(
            [
                [
                    paragraph(channel, 10, True, PURPLE),
                    paragraph("PAID", 12, True, colors.HexColor("#167447")),
                ]
            ],
            [width - 85, 85],
            [("BACKGROUND", (0, 0), (-1, -1), PALE)],
        ),
        Spacer(1, 15),
        table(
            [
                pair("Booking reference", enrolment.reference),
                pair("Transaction ID", payment.id),
                pair("Payment date (MYT)", paid_at.strftime("%d %b %Y, %H:%M")),
                pair("Student", snapshot["name"]),
                pair("Education level", f"Year {snapshot['year']}"),
                pair("Tuition package", f"{snapshot['plan']} / One month"),
            ],
            [width * 0.32, width * 0.68],
            [("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E5ED"))],
        ),
        Spacer(1, 22),
        paragraph("Classes included", 13, True),
        Spacer(1, 8),
        table(
            [
                [
                    paragraph("Subject", 10, True, colors.white),
                    paragraph("Schedule / MYT", 10, True, colors.white),
                    paragraph("Tutor", 10, True, colors.white),
                ],
                *[
                    [
                        paragraph(slot["name"]),
                        paragraph(f"{DAYS[slot['day']]} {slot['start']}"),
                        paragraph(slot["tutor"]),
                    ]
                    for slot in snapshot["classes"]
                ],
            ],
            [width * 0.32, width * 0.34, width * 0.34],
            [
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PALE, colors.white]),
            ],
        ),
        Spacer(1, 22),
        table(
            [
                [
                    paragraph("Total paid (MYR)", 13, True, colors.white),
                    paragraph(amount, 19, True, colors.white),
                ]
            ],
            [width * 0.56, width * 0.44],
            [("BACKGROUND", (0, 0), (-1, -1), PURPLE)],
        ),
        Spacer(1, 18),
        paragraph("Thank you for choosing EduFlow AI.", 10, True),
        paragraph(
            "Computer-generated test receipt. No real funds were collected.",
            9,
            color=MUTED,
        ),
    ]
    doc.build(story)
    return output.getvalue()
