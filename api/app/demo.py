"""Synthetic Malaysian tuition centre. Never enable on a real tenant."""

from datetime import timedelta

from sqlalchemy import select

from .auth import User
from .db import now
from .models import Class, Collection, Plan, PlanSubject, Source, Student, Subject
from .payments import payment, transition
from .retrieval import index
from .tuition import Booking, Selection, quote_for, reserve

identities = {r: r + "@demo.invalid" for r in ["parent", "admin", "super_admin"]}
guides = [
    (
        "Refunds · Bayaran balik",
        "Refund requests must reach tuition support within seven days of payment and before the first lesson. Use /support with the enrolment reference.\n\nPermohonan bayaran balik mesti dibuat dalam tujuh hari selepas bayaran dan sebelum kelas pertama. Guna /support bersama rujukan pendaftaran.",
    ),
    (
        "Missed lessons · Kelas ganti",
        "If your child will miss a class, contact the tutor at least 24 hours in advance. A replacement lesson depends on availability.\n\nJika anak tidak hadir, maklumkan kepada tutor sekurang-kurangnya 24 jam lebih awal. Kelas ganti bergantung pada kekosongan.",
    ),
    (
        "Registration · Pendaftaran",
        "To register a child, choose a school year, weekly classes and a monthly plan. Confirm the booking before paying. A receipt appears after successful payment.\n\nUntuk daftar anak, pilih darjah, kelas mingguan dan pakej bulanan. Sahkan tempahan sebelum membayar. Resit dikeluarkan selepas bayaran berjaya.",
    ),
    (
        "Online classroom · Kelas dalam talian",
        "All lessons take place online. Each weekly lesson lasts 60 minutes. Schedules use Malaysia time (UTC+8).\n\nSemua kelas dijalankan dalam talian selama 60 minit setiap minggu mengikut waktu Malaysia (UTC+8).",
    ),
    (
        "Contact · Hubungi kami",
        "Support hours are Monday to Friday, 9 am to 5 pm Malaysia time. Type /support followed by your question.\n\nWaktu operasi Isnin hingga Jumaat, 9 pagi hingga 5 petang. Taip /support diikuti soalan anda.",
    ),
]


def seed(db):
    admin_user = db.scalar(select(User).filter_by(email=identities["admin"]))
    if admin_user:
        for title, body in guides:
            for source in db.scalars(
                select(Source).filter_by(
                    owner=admin_user.id, title=title, body=body, scope="family"
                )
            ):
                source.scope = "public"
        db.commit()
        return
    if db.scalar(select(User.id).limit(1)):
        raise RuntimeError("Use a dedicated demo database.")
    parent, admin, superuser = [
        User(name=n, role=r, email=identities[r], verified=True)
        for r, n in zip(identities, ["Nadia Rahman", "Sarah Lim", "Hakim Noor"])
    ]
    db.add_all([parent, admin, superuser])
    db.flush()
    folder = Collection(owner=admin.id, name="Tuition", color=0)
    db.add(folder)
    db.flush()
    for title, body in guides:
        index(
            db,
            Source(
                owner=admin.id,
                collection=folder.id,
                title=title,
                kind="note",
                scope="public",
                body=body,
            ),
        )
    subjects = []
    slots = {}
    for day, (en, ms, tutor) in enumerate(
        [
            ("Mathematics", "Matematik", "Farah Ali"),
            ("English", "Bahasa Inggeris", "Daniel Lee"),
            ("Science", "Sains", "Priya Menon"),
            ("Bahasa Melayu", "Bahasa Melayu", "Nora Hassan"),
            ("History", "Sejarah", "Irfan Azmi"),
            ("Mandarin", "Bahasa Cina", "Sofia Tan"),
        ]
    ):
        s = Subject(name=en, malay=ms)
        subjects.append(s)
        db.add(s)
        db.flush()
        for year in range(1, 7):
            slot = Class(
                subject=s.id,
                year=year,
                day=day,
                start=f"{15 + year:02d}:00",
                tutor=tutor,
                capacity=16,
            )
            slots[year, day] = slot
            db.add(slot)
    plans = []
    for name, price, limit in [
        ("Basic", 120, 2),
        ("Plus", 210, 4),
        ("Complete", 280, 6),
    ]:
        p = Plan(name=name, price=price, limit=limit)
        plans.append(p)
        db.add(p)
        db.flush()
        db.add_all(PlanSubject(plan=p.id, subject=s.id) for s in subjects)
    db.flush()
    for i, name in enumerate(
        [
            "Amira",
            "Haziq",
            "Mei Lin",
            "Yasmin",
            "Ravi",
            "Zara",
            "Ben",
            "Siti",
            "Maya",
            "Arif",
            "Jia Yi",
            "Rayyan",
            "Lily",
            "Dina",
            "Nabil",
            "Sara",
            "Iris",
            "Kai",
            "Ethan",
            "Azra",
        ]
    ):
        u = (
            parent
            if i < 2
            else User(
                name="Family " + str(i),
                role="parent",
                email=f"family{i}@demo.invalid",
                verified=True,
            )
        )
        db.add(u)
        db.flush()
        year = [5, 3][i] if i < 2 else i % 6 + 1
        s = Student(name=name, year=year, owner=u.id)
        db.add(s)
        db.flush()
        keys = [0, 2, 3] if i == 0 else [1, 4] if i == 1 else [i % 6, (i + 2) % 6]
        selection = Selection(
            student=s.id,
            classes=[slots[year, k].id for k in keys],
            plan=plans[1 if i == 0 else 0].id,
        )
        summary = quote_for(db, u, selection)
        e = reserve(
            db,
            u,
            Booking(
                **selection.model_dump(),
                quote=summary["quote"],
                request_key="initial-demo-" + str(i),
            ),
        )
        db.flush()
        pmt = payment(db, e)
        pmt.channel = "Demo"
        created = now() - timedelta(days=i + 1)
        e.created_at = pmt.created_at = created
        transition(db, e, pmt, "CONFIRMED", "sample-" + str(i))
        e.confirmed = pmt.paid_at = created
        db.flush()
    db.commit()
