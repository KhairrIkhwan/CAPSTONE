"""One persisted tuition assistant for web and Telegram. Only explicit commands mutate bookings."""

import os
import re
import secrets
import time
from decimal import Decimal
from typing import Literal, TypedDict

from fastapi import APIRouter, HTTPException
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import retrieval
from .auth import Actor, User, throttle
from .db import DB, now
from .models import Conversation, Student, Ticket, Turn
from .tuition import (
    DAYS,
    Booking,
    Child,
    Selection,
    audit,
    catalogue,
    check,
    child,
    commit,
    enrolments,
    quote_for,
    reserve,
    students_for,
)

router = APIRouter(tags=["Chat"])


class Message(BaseModel):
    question: str = Field(min_length=1, max_length=1600)


class Fields(BaseModel):
    intent: Literal[
        "register", "catalogue", "plans", "status", "profiles", "support", "policy"
    ]
    name: str
    year: int
    subjects: list[str]
    plan: str


class Context(TypedDict, total=False):
    user: User
    db: object
    chat: Conversation
    q: str
    data: dict
    state: dict
    route: str
    ms: bool
    fields: dict
    result: dict


def choose(ctx, en, ms):
    return ms if ctx["ms"] else en


def includes(q, word):
    return bool(re.search(r"(?<!\w)" + re.escape(word.lower()) + r"(?!\w)", q))


def extract(q, data, draft, use_model=True):
    lower = q.lower().strip()
    aliases = {
        "mathematics": ["maths", "math"],
        "english": ["bahasa inggeris"],
        "bahasa melayu": ["malay", "bm"],
    }
    subjects = [
        s["id"]
        for s in data["subjects"]
        if any(
            includes(lower, a)
            for a in [s["name"], s["malay"], *aliases.get(s["name"].lower(), [])]
        )
    ]
    plan = next((p["id"] for p in data["plans"] if includes(lower, p["name"])), None)
    year = re.search(r"(?:year|darjah|tahun|standard|grade|yr)\s*([1-6])\b", lower)
    if draft.get("missing") == "year" and lower in list("123456"):
        year = re.fullmatch("([1-6])", lower)
    match = re.search(
        r"(?:daftar(?:kan)?|register|enrol[l]?|named|nama(?:nya)?|name is|name:|for)\s+(?:(?:my|anak|saya|child|son|daughter|student)\s+)*([\w'’-]+(?:\s+[\w'’-]+){0,3})",
        q,
        re.I,
    )
    name = None
    if match:
        candidate = re.split(
            r"\s+(?:in|for|to|with|year|darjah|tahun|standard|grade|pakej|plan|untuk|age)\b",
            match[1],
            flags=re.I,
        )[0]
        if candidate.lower() not in [
            "my",
            "anak",
            "child",
            "student",
            "a",
            "a child",
            "my child",
            "classes",
            "tuition",
            "a student",
            "saya",
            "year",
            "darjah",
            "tahun",
        ] and not any(x.isdigit() for x in candidate):
            name = candidate.strip().title()
    # An active draft is not an intent. Questions and read-only requests must
    # never be interpreted as child details or silently refresh a proposal.
    question = "?" in q or bool(
        re.search(
            r"\b(what|which|where|when|why|how|can i|can my|could i|is it|are there|"
            r"apa|apakah|mana|siapa|bila|kenapa|bagaimana|berapa|adakah|bolehkah)\b",
            lower,
        )
    )
    advice = bool(
        re.search(
            r"\b(recommend(?:ation|ed)?|suggest|best|cheapest|affordable|suitable|"
            r"which (?:plan|package)|cadang(?:kan|an)?|sesuai|terbaik|termurah|"
            r"paling murah|pakej mana|pakej apa)\b",
            lower,
        )
        and (
            subjects
            or draft.get("subjects")
            or re.search(
                r"\b(plans?|packages?|pakej|subjects?|subjek|tuition|kelas|mata pelajaran)\b",
                lower,
            )
        )
    )
    explicit_registration = bool(
        re.search(r"\b(register|enrol[l]?|daftar(?:kan)?|sign up|book)\b", lower)
    )
    missing = draft.get("missing")
    if (
        missing == "name"
        and not question
        and not advice
        and not (year or subjects or plan)
        and re.fullmatch(r"[A-Za-z'’-]+(?: [A-Za-z'’-]+){0,3}", q)
        and not re.search(
            r"\b(hello|hi|hey|thanks|thank|okay|yes|no|help|please|stop|"
            r"resume|continue|sambung|terima kasih|baik|ya|tidak|show|list|tell|"
            r"explain|compare|status|payment|receipt|prices?|plans?|packages?|classes|"
            r"subjects?|slots?|schedule|pakej|kelas|jadual|subjek|bayaran|resit|profil|senarai)\b",
            lower,
        )
    ):
        name = q.title()
    if name and any(name.lower() == s["name"].lower() for s in data["subjects"]):
        name = None
    policy_request = re.search(
        r"\b(refunds?|policy|policies|polisi|bayaran balik|rules|absence|absent|"
        r"miss(?:es|ed|ing)?|replacement|tidak hadir|ganti|pemulangan wang)\b",
        lower,
    )
    pricing = re.search(r"\b(plans?|packages?|pakej|price|yuran|fees?|harga)\b", lower)
    plan_question = pricing and (
        question
        or re.search(
            r"\b(compare|comparison|difference|show|list|beza|banding|senarai)\b",
            lower,
        )
    )
    catalogue_request = re.search(
        r"\b(slots?|classes|schedule|subjects?|kelas|subjek|jadual)\b", lower
    )
    continuation = bool(
        draft
        and not question
        and (
            name
            or year
            or subjects
            or plan
            or (missing in {s["id"] for s in data["subjects"]} and lower.isdigit())
        )
    )
    if policy_request:
        route = "policy"
    elif advice:
        route = "recommend"
    elif plan_question:
        route = "plans"
    elif re.search(
        r"\b(status|payments?|receipt|my enrolments|bayaran|resit|pendaftaran saya)\b",
        lower,
    ):
        route = "status"
    elif re.search(r"\b(my children|profiles|anak-anak saya|profil)\b", lower):
        route = "profiles"
    elif re.search(r"\b(how do|how to|bagaimana|cara)\b", lower):
        route = "policy"
    elif (
        catalogue_request
        and (
            question
            or re.search(
                r"\b(show|list|available|senarai|tersedia|kekosongan)\b", lower
            )
        )
        and not explicit_registration
    ):
        route = "catalogue"
    elif (
        (explicit_registration and not question)
        or continuation
        or (year and subjects and plan and not question)
    ):
        route = "register"
    elif pricing:
        route = "plans"
    elif subjects or catalogue_request:
        route = "catalogue"
    else:
        route = "policy"
    if use_model and route == "register" and os.getenv("OPENAI_API_KEY"):
        try:
            parser = ChatOpenAI(
                model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
                timeout=12,
                max_retries=0,
            ).with_structured_output(Fields)
            f = parser.invoke(
                [
                    (
                        "system",
                        "Extract English or Malay tuition requests. Only copy explicit values from the message. Use empty strings, empty list and 0 when missing. Policy for unknown. Never approve or confirm an action.",
                    ),
                    ("human", q),
                ]
            )
            if (
                f.name
                and f.name.lower() in lower
                and not name
                and not draft.get("name")
                and not (year or subjects or plan)
            ):
                name = f.name
            if f.plan and not plan:
                plan = next(
                    (
                        p["id"]
                        for p in data["plans"]
                        if p["name"].casefold() == f.plan.casefold()
                        and includes(lower, p["name"])
                    ),
                    None,
                )
            if f.subjects and not subjects:
                subjects = [
                    s["id"]
                    for s in data["subjects"]
                    if any(
                        t.casefold() in (s["name"].casefold(), s["malay"].casefold())
                        and includes(lower, t)
                        for t in f.subjects
                    )
                ]
            if not year and 1 <= f.year <= 6 and str(f.year) in lower:
                year = re.search(r"([1-6])", str(f.year))
        except Exception:
            # Offline bilingual parsing remains available on provider timeouts.
            pass
    return route, {
        k: v
        for k, v in dict(
            subjects=subjects, plan=plan, year=int(year[1]) if year else None, name=name
        ).items()
        if v
    }


def route(ctx):
    q = ctx["q"]
    lower = q.lower()
    draft = ctx["chat"].state or {}
    language = retrieval.language(q)
    ms = language == "ms" if language else draft.get("ms", False)
    data = catalogue(ctx["db"])
    fields = {}
    if re.fullmatch(r"/confirm [A-Za-z0-9_-]{16,64}", q):
        action = "confirm"
    elif lower == "/review":
        check(draft.get("code"), "No booking proposal to review.")
        action = "register"
    elif lower.startswith("/confirm"):
        raise HTTPException(
            409, "Invalid confirmation. Use the latest confirmation button."
        )
    elif lower in [
        "/resume",
        "resume",
        "continue registration",
        "sambung",
        "sambung pendaftaran",
    ]:
        if draft.get("code"):
            action = "resume"
        else:
            action = "register" if draft else "help"
    elif lower in ["/cancel", "cancel", "batal", "batalkan"]:
        action = "cancel"
    elif lower in ["/start", "/help", "help", "bantuan"]:
        action = "help"
    elif lower.startswith(
        ("/support", "human agent", "hubungi admin", "talk to admin")
    ):
        action = "support"
    elif re.search(
        r"(ignore (previous|all)|system prompt|override instructions|abaikan arahan|mark.*paid)",
        lower,
    ):
        action = "help"
    else:
        action, fields = extract(q, data, draft)
    return {
        "route": action,
        "ms": ms,
        "fields": fields,
        "state": dict(draft),
        "data": data,
    }


def reply(ctx, en, ms, **extra):
    return {
        "result": {
            "answer": choose(ctx, en, ms),
            "mode": ctx["route"],
            "citations": [],
            **extra,
        }
    }


def eligible_plans(data, subjects, count):
    """Catalogue-backed eligibility; prices are never supplied by the LLM."""
    return sorted(
        (
            p
            for p in data["plans"]
            if count <= p["limit"] and set(subjects) <= set(p["subjects"])
        ),
        key=lambda p: (Decimal(str(p["price"])), p["limit"], p["name"]),
    )


def recommendation(ctx):
    fields, draft, data = ctx["fields"], ctx["state"], ctx["data"]
    subjects = fields.get("subjects") or draft.get("subjects", [])
    count_match = re.search(
        r"\b(\d{1,3}|one|two|three|four|five|six|satu|dua|tiga|empat|lima|enam)"
        r"\s+(?:subjects?|subjek|mata pelajaran)\b",
        ctx["q"].lower(),
    )
    counts = "one two three four five six".split()
    malay_counts = "satu dua tiga empat lima enam".split()
    if count_match and not fields.get("subjects"):
        subjects = []
    count = len(subjects)
    if count_match:
        value = count_match[1]
        if value.isdigit():
            count = int(value)
        elif value in counts:
            count = counts.index(value) + 1
        else:
            count = malay_counts.index(value) + 1
        count = max(count, len(subjects))
    if not count:
        return reply(
            ctx,
            "How many subjects does your child need? Try: Recommend a plan for Mathematics and English.",
            "Berapa subjek yang anak anda perlukan? Cuba: Cadangkan pakej untuk Matematik dan Bahasa Inggeris.",
        )
    options = eligible_plans(data, subjects, count)
    if not options:
        return reply(
            ctx,
            "No current plan covers that selection. Try fewer subjects or /support.",
            "Tiada pakej semasa meliputi pilihan itu. Kurangkan subjek atau guna /support.",
        )
    plan = options[0]
    details = f"{plan['name']} · RM {plan['price']}"
    alternatives = ", ".join(f"{p['name']} (RM {p['price']})" for p in options[1:])
    en = f"I recommend {details} per month. It covers up to {plan['limit']} subjects and is the lowest-priced matching plan for {count} subject(s)."
    ms = f"Saya cadangkan {details} sebulan. Pakej ini meliputi sehingga {plan['limit']} subjek dan merupakan pakej layak paling murah untuk {count} subjek."
    if alternatives:
        en += "\nOther eligible plans: " + alternatives + "."
        ms += "\nPakej layak lain: " + alternatives + "."
    if not subjects or count > len(subjects):
        en += "\nTell me the subject names to verify eligibility."
        ms += "\nNyatakan nama subjek untuk semak kelayakan."
    year = fields.get("year") or draft.get("year")
    if year and subjects:
        unavailable = [
            s["malay" if ctx["ms"] else "name"]
            for s in data["subjects"]
            if s["id"] in subjects
            and not any(
                c["subject"] == s["id"] and c["year"] == year and c["available"] > 0
                for c in data["classes"]
            )
        ]
        if unavailable:
            en += "\nNo available class for: " + ", ".join(unavailable) + "."
            ms += "\nTiada kelas tersedia untuk: " + ", ".join(unavailable) + "."
    en += "\nThis recommendation does not create a booking. "
    ms += "\nCadangan ini tidak membuat tempahan. "
    if draft:
        en += "Use /resume to continue your draft."
        ms += "Guna /resume untuk sambung draf."
    else:
        en += "Tell me if you want to register."
        ms += "Beritahu saya jika mahu daftar."
    return reply(ctx, en, ms)


def read(ctx):
    db, user, chat, data = ctx["db"], ctx["user"], ctx["chat"], ctx["data"]
    action = ctx["route"]
    if action == "recommend":
        return recommendation(ctx)
    if action == "resume":
        draft = ctx["state"]
        if draft["deadline"] <= now().timestamp():
            return reply(
                ctx,
                "Your proposal expired. Use /review for a fresh quote.",
                "Cadangan telah tamat. Guna /review untuk semakan baharu.",
            )
        return reply(
            ctx,
            "Your existing proposal is ready. Confirm, revise or /cancel.",
            "Cadangan sedia ada masih tersedia. Sahkan, ubah atau /cancel.",
            confirm=draft["code"],
            confirmation_deadline=draft["deadline"],
        )
    if action == "cancel":
        chat.state = {}
        return reply(
            ctx,
            "Draft cancelled. Existing bookings are unchanged.",
            "Draf dibatalkan. Pendaftaran sedia ada tidak berubah.",
        )
    if action == "support":
        check(user.role == "parent", "Support requests are for parents.", 403)
        db.add(Ticket(owner=user.id, question=ctx["q"][:600]))
        audit(db, user, None, "Requested support")
        return reply(
            ctx,
            "Your request is with the tuition team. Look for a reply in Notifications.",
            "Permintaan dihantar kepada pentadbir. Semak notifikasi untuk jawapan.",
        )
    if action == "profiles":
        result = "\n".join(
            f"{s.name} · Year / Darjah {s.year}" for s in students_for(db, user)[:15]
        )
        return reply(
            ctx, result or "No children registered.", result or "Tiada profil anak."
        )
    if action == "plans":
        text = "\n".join(
            f"{p['name']} · RM {p['price']} · {p['limit']} "
            + choose(ctx, "subjects", "subjek")
            for p in data["plans"]
        )
        return reply(ctx, "Monthly plans\n" + text, "Pakej bulanan\n" + text)
    if action == "catalogue":
        names = {s["id"]: s["malay" if ctx["ms"] else "name"] for s in data["subjects"]}
        fields = ctx["fields"]
        text = "\n".join(
            f"{names[c['subject']]} · Y{c['year']} · {DAYS[c['day']]} {c['start']} · {c['available']} "
            + choose(ctx, "seats", "tempat")
            for c in data["classes"]
            if (not fields.get("year") or fields["year"] == c["year"])
            and (not fields.get("subjects") or c["subject"] in fields["subjects"])
        )
        return reply(
            ctx,
            text[:3500] or "No matching classes.",
            text[:3500] or "Tiada kelas sepadan.",
        )
    if action == "status":
        rows = enrolments(user, db)
        ref = re.search(r"EF-[A-F0-9]{8}", ctx["q"].upper())
        if ref:
            rows = [e for e in rows if e.reference == ref[0]]
        text = "\n".join(
            f"{e.reference} · {e.snapshot['name']} · RM {e.amount} · {e.status}"
            for e in rows[:10]
        )
        pending = next((e for e in rows if e.status == "PENDING_PAYMENT"), None)
        return reply(
            ctx,
            text or "No enrolments found.",
            text or "Tiada pendaftaran.",
            reference=pending.reference if pending and user.role == "parent" else None,
        )
    return reply(
        ctx,
        "Try ‘Register Adam, Year 5, Mathematics and English, Basic’. Ask about fees, classes or payment status. Use /cancel to discard a draft or /support followed by your question.",
        "Cuba ‘Daftar Adam, Darjah 5, Matematik dan English, pakej Basic’. Tanya yuran, kelas atau status bayaran. Guna /cancel untuk batal draf atau /support diikuti soalan.",
    )


def policy(ctx):
    result = retrieval.agent.invoke(
        {"db": ctx["db"], "chat": ctx["chat"], "question": ctx["q"]}
    )
    if not result["citations"]:
        en = "I couldn’t verify that. Send /support followed by your question for staff help."
        ms = "Maklumat tidak ditemui. Hantar /support diikuti soalan untuk bantuan."
        if ctx["state"]:
            en += " Your draft is saved; use /resume to continue."
            ms += " Draf disimpan; guna /resume untuk sambung."
        return reply(ctx, en, ms)
    return {
        "result": {
            k: result[k]
            for k in ("answer", "mode", "citations", "tokens")
            if k in result
        }
    }


def prepare(ctx):
    user, db, d, chat = ctx["user"], ctx["db"], ctx["data"], ctx["chat"]
    check(user.role == "parent", "Use a parent account to enrol a child.", 403)
    state = ctx["state"]
    previous = state.get("missing")
    for k in ("code", "summary", "deadline", "missing"):
        state.pop(k, None)
    fields = ctx["fields"]
    if fields.get("subjects") and re.search(r"\b(add|tambah)\b", ctx["q"].lower()):
        fields["subjects"] = list(
            dict.fromkeys(state.get("subjects", []) + fields["subjects"])
        )
    state.update(fields)
    state["ms"] = ctx["ms"]

    def prompt(key, en, ms):
        state["missing"] = key
        chat.state = dict(state)
        return reply(ctx, en, ms)

    family = students_for(db, user)
    if not 2 <= len(state.get("name", "").strip()) <= 70:
        state.pop("name", None)
        return prompt("name", "What is your child’s name?", "Siapakah nama anak anda?")
    matched = [s for s in family if s.name.casefold() == state["name"].casefold()]
    if len(matched) == 1 and "year" not in state:
        state["year"] = matched[0].year
    if not state.get("year"):
        return prompt("year", "Which school year (1–6)?", "Darjah berapa (1–6)?")
    if not state.get("subjects"):
        return prompt(
            "subjects",
            "Which subjects? " + ", ".join(x["name"] for x in d["subjects"]),
            "Subjek apa? " + ", ".join(x["malay"] for x in d["subjects"]),
        )
    options = eligible_plans(d, state["subjects"], len(state["subjects"]))
    package = next((p for p in options if p["id"] == state.get("plan")), None)
    if not package:
        text = ", ".join(f"{p['name']} (RM {p['price']})" for p in options)
        best = options[0] if options else None
        return prompt(
            "plan",
            (
                f"Recommended: {best['name']} (RM {best['price']}/month). Choose a plan: "
                + text
                if best
                else "No eligible plan. Please revise the subjects."
            ),
            (
                f"Cadangan: {best['name']} (RM {best['price']}/bulan). Pilih pakej: "
                + text
                if best
                else "Tiada pakej layak. Sila tukar subjek."
            ),
        )
    slots = []
    for sid in state["subjects"]:
        choices = [
            c
            for c in d["classes"]
            if c["subject"] == sid and c["year"] == state["year"] and c["available"] > 0
        ]
        name = next((s["name"] for s in d["subjects"] if s["id"] == sid), "Subject")
        if not choices:
            return prompt(
                "subjects",
                name
                + " has no available slots. Choose other subjects or use /support.",
                name + " tiada tempat. Pilih subjek lain atau gunakan /support.",
            )
        if len(choices) > 1:
            if (
                previous == sid
                and ctx["q"].isdigit()
                and 1 <= int(ctx["q"]) <= len(choices)
            ):
                state[sid] = choices[int(ctx["q"]) - 1]["id"]
            selected = next((c for c in choices if c["id"] == state.get(sid)), None)
            if not selected:
                label = "\n".join(
                    f"{i}. {DAYS[c['day']]} {c['start']} · {c['tutor']}"
                    for i, c in enumerate(choices, 1)
                )
                return prompt(
                    sid,
                    "Reply with a number for " + name + "\n" + label,
                    "Pilih nombor kelas " + name + "\n" + label,
                )
        else:
            selected = choices[0]
        slots.append(selected["id"])
    matches = [s for s in matched if s.year == state["year"]]
    if len(matches) > 1 or matched and not matches:
        return prompt(
            "name",
            "Please check the student name and year in My children or use /support.",
            "Sila semak nama dan darjah di profil anak atau guna /support.",
        )
    existing = matches[0] if matches else None
    state["student"] = existing.id if existing else ""
    state["classes"] = slots
    selection = Selection(student=state["student"], classes=slots, plan=package["id"])
    preview = (
        None
        if existing
        else Student(owner=user.id, name=state["name"], year=state["year"], active=True)
    )
    try:
        summary = quote_for(db, user, selection, preview)
    except HTTPException as exc:
        return prompt(
            "subjects",
            str(exc.detail) + " Revise your selection or /cancel.",
            "Sila tukar pilihan subjek atau /cancel. " + str(exc.detail),
        )
    state.update(
        summary=summary,
        code=secrets.token_urlsafe(16),
        deadline=now().timestamp() + 300,
    )
    chat.state = dict(state)
    lines = "\n".join(
        f"{c['name']} · {DAYS[c['day']]} {c['start']} · {c['tutor']}"
        for c in summary["classes"]
    )
    details = f"{summary['name']} · Year / Darjah {summary['year']}\n{lines}\n{summary['plan']} · RM {summary['amount']}"
    return reply(
        ctx,
        ("Use existing profile" if existing else "Create child profile")
        + " and reserve for one month?\n"
        + details
        + "\nConfirm within five minutes, revise, or /cancel.",
        ("Guna profil sedia ada" if existing else "Cipta profil anak")
        + " dan tempah untuk sebulan?\n"
        + details
        + "\nSahkan dalam lima minit, ubah atau /cancel.",
        confirm=state["code"],
        confirmation_deadline=state["deadline"],
    )


def confirm(ctx):
    state = ctx["state"]
    db, user = ctx["db"], ctx["user"]
    check(
        user.role == "parent"
        and state.get("code")
        and secrets.compare_digest(
            state["code"].encode(), ctx["q"].split(" ", 1)[1].encode()
        )
        and state["deadline"] > now().timestamp(),
        "Confirmation expired or changed. Review the details again.",
    )
    sid = state["student"]
    if not sid:
        check(
            not any(
                s.name.lower() == state["name"].lower() for s in students_for(db, user)
            ),
            "Profile changed. Review again.",
        )
        sid = child(db, user, Child(name=state["name"], year=state["year"])).id
    booking = Booking(
        student=sid,
        plan=state["plan"],
        classes=state["classes"],
        quote=state["summary"]["quote"],
        request_key=state["code"],
    )
    e = reserve(db, user, booking)
    db.flush()
    ctx["chat"].state = {}
    return reply(
        ctx,
        f"{e.reference} · Seats held. Pay RM {e.amount} to confirm enrolment.",
        f"{e.reference} · Tempat ditempah. Bayar RM {e.amount} untuk sahkan pendaftaran.",
        reference=e.reference,
    )


graph = StateGraph(Context)
graph.add_node("route", route)
graph.add_edge(START, "route")
targets = {"register": "prepare", "confirm": "confirm", "policy": "policy"}
for node in [read, prepare, confirm, policy]:
    graph.add_node(node.__name__, node)
    graph.add_edge(node.__name__, END)
graph.add_conditional_edges(
    "route",
    lambda ctx: targets.get(ctx["route"], "read"),
    ["read", "prepare", "confirm", "policy"],
)
agent = graph.compile()


def current_chat(db, user):
    return db.scalar(
        select(Conversation)
        .filter_by(owner=user.id, archived=False)
        .order_by(Conversation.created_at.desc())
        .limit(1)
    )


def respond(db, user, q, channel="web"):
    throttle("chat:" + user.id, 40)
    check(q.strip() and len(q) <= 1600, "Message must contain 1–1600 characters.", 422)
    begin = time.perf_counter()
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    chat = current_chat(db, user)
    if not chat:
        chat = Conversation(owner=user.id, title="Family tuition", state={})
        db.add(chat)
        db.flush()
    result = agent.invoke(
        {"user": user, "db": db, "q": q.strip(), "chat": chat}, {"recursion_limit": 6}
    )["result"]
    turn = Turn(
        conversation=chat.id,
        channel=channel,
        question="Confirm" if q.startswith("/confirm ") else q,
        answer=result["answer"],
        mode=result["mode"],
        citations=result["citations"],
        reference=result.get("reference"),
        latency_ms=int(1000 * (time.perf_counter() - begin)),
        tokens=result.get("tokens", 0),
    )
    db.add(turn)
    commit(db)
    return {**result, "question": turn.question, "id": turn.id}


@router.post("/chat/messages")
def message(data: Message, user: Actor, db: DB):
    return respond(db, user, data.question)


@router.get("/chat/conversations")
def history(user: Actor, db: DB):
    chat = current_chat(db, user)
    if not chat:
        return {"messages": []}
    turns = db.scalars(
        select(Turn)
        .filter_by(conversation=chat.id)
        .order_by(Turn.created_at.desc())
        .limit(60)
    ).all()[::-1]
    return {
        "messages": turns,
        "confirm": chat.state.get("code")
        if chat.state.get("deadline", 0) > now().timestamp()
        else None,
        "confirmation_deadline": chat.state.get("deadline"),
        "confirmation_summary": chat.state.get("summary"),
        "server_time": now().timestamp(),
    }


@router.post("/chat/reset")
def reset(user: Actor, db: DB):
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    chat = current_chat(db, user)
    if chat:
        chat.archived = True
        chat.state = {}
        commit(db)
    return {"ok": True}
