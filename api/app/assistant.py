"""Run the persisted bilingual assistant. Booking changes require explicit commands."""

import re
import secrets
import time
from decimal import Decimal
from typing import TypedDict

from fastapi import APIRouter, HTTPException
from langchain_core.callbacks import get_usage_metadata_callback
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import conversation, retrieval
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
    """Limit a chat request to one non-empty user message."""

    question: str = Field(min_length=1, max_length=1600)


class Context(TypedDict, total=False):
    """State passed between nodes in the shared assistant workflow graph."""

    user: User
    channel: str
    db: object
    chat: Conversation
    q: str
    data: dict
    state: dict
    route: str
    ms: bool
    fields: dict
    language: str
    result: dict


def choose(ctx, en, ms):
    """Select response text matching the conversation's detected language."""
    return ms if ctx["ms"] else en


def includes(q, word):
    """Match a whole word so short catalogue terms do not match substrings."""
    return bool(re.search(r"(?<!\w)" + re.escape(word.lower()) + r"(?!\w)", q))


def extract(q, data, draft):
    """Parse booking details from a message using the current catalogue."""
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
        r"(?:daftar(?:kan)?|register|enrol[l]?|named|nama(?:nya)?|name is|name:|book for)\s+(?:(?:my|anak|saya|child|son|daughter|student)\s+)*([\w'’-]+(?:\s+[\w'’-]+){0,3})",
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
        if (
            not re.match(
                r"^(for|to|in|with|untuk|kelas|tuition|tuisyen|akaun|account|my child|anak saya|year|darjah|tahun)\b",
                candidate,
                re.I,
            )
            and candidate.lower()
            not in [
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
            ]
            and not any(x.isdigit() for x in candidate)
        ):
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
            r"\b(recommend(?:ation|ed)?|suggest(?:ions?)?|best|cheapest|affordable|suitable|"
            r"which (?:plan|package)|cadang(?:kan|an)?|sesuai|terbaik|termurah|"
            r"berbaloi|paling murah|pakej mana|pakej apa)\b",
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
        and not (year or subjects or plan or explicit_registration)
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
    return route, {
        k: v
        for k, v in dict(
            subjects=subjects, plan=plan, year=int(year[1]) if year else None, name=name
        ).items()
        if v
    }


def consultation(q, data, preferences, booking=None, guest=False):
    """Answer browsing turns without a write-capable route and offer registration handoff."""
    lower = q.casefold()
    lang = retrieval.language(q) or preferences.get("language", "en")
    if (
        conversation.SALAM.match(lower)
        and not retrieval.language(q)
        or lower.strip(".!? ")
        in {
            "salam",
            "assalamualaikum",
            "hai",
            "terima kasih",
            "baik",
            "jumpa lagi",
            "apa khabar",
        }
    ):
        lang = "ms"
    subject_choice = re.fullmatch(r"Y([1-6]) · (.+)", q)
    if subject_choice:
        subject = next(
            (
                s
                for s in data["subjects"]
                if subject_choice[2] in (s["name"], s["malay"])
            ),
            None,
        )
        if subject:
            return (
                "catalogue",
                {"year": int(subject_choice[1]), "subjects": [subject["id"]]},
                preferences.get("language", lang),
                q,
            )
        return "clarify", {}, lang, q
    choice = conversation.picked(q)
    if choice:
        action, locale = choice
        if action.startswith("year"):
            return "subjects", {"year": int(action[-1])}, locale, q
        return action, {}, locale, q
    intent = conversation.social(q)
    if intent and re.fullmatch(
        r"(?:hello+|hi+|hey+|thank(?:s| you)|bye|goodbye|how are you)[.!? ]*", lower
    ):
        lang = "en"
    fields = {}
    query = q
    if not booking and lower in ("1", "2", "3", "4", "5", "6"):
        if preferences.get("topic") in (
            "primary",
            "overview",
            "subjects",
        ) and not preferences.get("year"):
            return "subjects", {"year": int(lower)}, lang, q
        if preferences.get("topic") == "recommend" and not preferences.get("subjects"):
            return "recommend", {}, lang, f"{lower} subjects"
    if not intent:
        intent, fields = extract(q, data, booking or {})
        explicit = re.search(
            r"\b(register|enrol[l]?|daftar(?:kan)?|sign up|book)\b", lower
        )
        if (
            guest
            and preferences
            and any(lower == p["name"].casefold() for p in data["plans"])
        ):
            intent = "register"
        browsing_only = re.search(
            r"\b(just (?:looking|browsing)|not (?:ready to )?(?:register|book|enrol)|belum (?:nak |mahu )?daftar|survey dulu)\b",
            lower,
        )
        if browsing_only:
            return "overview", {}, lang, q
        if re.search(
            r"\b(?:am i (?:in my (?:acc|account)|signed in|logged in)|"
            r"(?:my|parent) account (?:status|details)|saya (?:dah|sudah) (?:login|log masuk)|"
            r"(?:register|create|open|daftar|buka)(?: an?| my| parent)? (?:account|akaun))\b",
            lower,
        ) or lower in {"/account", "/register", "my account", "akaun saya"}:
            return ("register" if guest else "account"), {}, lang, q
        topics = retrieval.topics(q)
        if topics - {"registration"} or re.search(
            r"\btidak (?:dapat|boleh) hadir\b", lower
        ):
            return "policy", {}, lang, q
        if intent in ("profiles", "status") or (
            intent == "register"
            and (booking or explicit or guest and fields.get("plan"))
        ):
            return intent, fields, lang, query
        if re.search(
            r"\b(compare|versus|vs|difference|differences|beza|bezanya|bandingkan)\b",
            lower,
        ) and (fields.get("plan") or re.search(r"\b(plans?|packages?|pakej)\b", lower)):
            fields.pop("plan", None)
            return "compare", fields, lang, q
        if re.search(
            r"\b(who (?:teaches|are the tutors)|tutors?|teachers?|cikgu|pengajar)\b",
            lower,
        ) and not retrieval.topics(q):
            return "tutors", fields, lang, q
        if (
            not retrieval.topics(q)
            and not fields.get("subjects")
            and re.search(
                r"\b(secondary school|secondary|sekolah menengah|primary school|primary|sekolah rendah)\b",
                lower,
            )
        ):
            level = (
                "secondary" if re.search(r"secondary|menengah", lower) else "primary"
            )
            return level, fields, lang, q
        if re.search(r"\b(how much|berapa harga|berapa sebulan|monthly cost)\b", lower):
            intent = (
                "recommend"
                if fields.get("subjects") or preferences.get("subjects")
                else "plans"
            )
        elif re.search(
            r"\b(what time|what day|when are|pukul berapa|hari apa|tutors?|teachers?)\b",
            lower,
        ):
            intent = "catalogue"
        elif (
            re.search(
                r"\b(what|which|apa|apakah|senarai|senaraikan|list|offer)\b", lower
            )
            and re.search(r"\b(subjects?|subjek|mata pelajaran)\b", lower)
            and not fields.get("subjects")
            and intent == "catalogue"
        ):
            intent = "subjects"
        elif intent == "register" or intent == "policy" and fields.get("year"):
            intent = "catalogue"
        elif (
            intent in ("policy", "catalogue")
            and not fields.get("subjects")
            and not fields.get("year")
            and re.search(r"\b(tuition|tuisyen|survey|browsing)\b", lower)
            and not retrieval.topics(q)
        ):
            intent = "overview"
        # Don't let a probabilistic classification override an explicit request.
        # Keep interpretation for dialects, translations and ambiguous turns.
        if intent in {"plans", "recommend", "subjects", "overview"} or topics:
            return intent, fields, lang, query
        if intent == "catalogue" and (
            fields.get("year")
            or len(fields.get("subjects", [])) > 1
            or re.search(
                r"\b(schedule|jadual|what time|what day|pukul berapa)\b", lower
            )
            or preferences.get("year")
            and fields.get("subjects")
        ):
            return intent, fields, lang, query
        if preferences.get("subjects") and re.search(
            r"\b(suggest(?:ions?)?|recommend(?:ation)?|cadang(?:an|kan)?|berbaloi)\b",
            lower,
        ):
            return "recommend", fields, lang, q
        interpreted = conversation.interpret(q, preferences, data)
        if interpreted:
            intent, lang, query = (
                interpreted.intent,
                interpreted.language,
                interpreted.query,
            )
            if lang.lower().split("-")[0] in ("ms", "en"):
                lang = lang.lower().split("-")[0]
            _, normalized = extract(query, data, {})
            fields = {**normalized, **fields}
            if intent == "compare":
                fields.pop("plan", None)
    return intent, fields, lang, query


def preferences_from(state):
    """Recover saved recommendation preferences from the conversation state."""
    return {k: state[k] for k in ("year", "subjects", "plan") if k in state}


def route(ctx):
    """Choose the next assistant node from the user's intent and saved draft."""
    q = ctx["q"]
    lower = q.lower()
    draft = ctx["chat"].state or {}
    language = retrieval.language(q)
    ms = language == "ms" if language else draft.get("ms", False)
    data = catalogue(ctx["db"])
    draft = dict(draft)
    browsing = draft.pop("consultation", {})
    fields = {}
    if re.fullmatch(r"/confirm [A-Za-z0-9_-]{16,64}", q):
        action = "confirm"
    elif lower.strip(".! ") in {"confirm", "sahkan"}:
        # Plain text can only confirm the immediately preceding proposal on
        # this channel. The original token and deadline are still validated.
        last = ctx["db"].scalar(
            select(Turn)
            .filter_by(conversation=ctx["chat"].id)
            .order_by(Turn.created_at.desc())
            .limit(1)
        )
        check(
            draft.get("code")
            and last
            and last.mode in ("register", "resume")
            and last.channel == ctx["channel"],
            "Review the latest booking before confirming. Use /resume.",
        )
        q = "/confirm " + draft["code"]
        action = "confirm"
    elif lower == "/schedule" or re.search(
        r"\b(my (?:child['’]s |kids['’] |class |tuition )?(?:schedule|timetable)|jadual (?:kelas |tuisyen )?(?:anak )?saya)\b",
        lower,
    ):
        action = "schedule"
    elif lower == "/bookings" or re.search(r"\b(my bookings?|tempahan saya)\b", lower):
        action = "bookings"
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
            draft = draft or preferences_from(browsing)
            action = "register" if draft else "welcome"
    elif lower in ["/cancel", "cancel", "batal", "batalkan"]:
        action = "cancel"
    elif lower in ["/help", "help", "bantuan"]:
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
        preferences = {**preferences_from(draft), **browsing}
        action, fields, language, query = consultation(q, data, preferences, draft)
        if action not in ("register", "profiles", "status"):
            preferences.update(preferences_from(fields))
            preferences["language"] = language
            if action == "welcome":
                preferences["greetings"] = preferences.get("greetings", 0) + 1
            if action in (
                "overview",
                "primary",
                "subjects",
                "recommend",
                "plans",
                "catalogue",
                "policy",
            ):
                preferences["topic"] = action
            ctx["chat"].state = {**draft, "consultation": preferences}
            return dict(
                route=action,
                ms=language == "ms",
                fields=preferences,
                state=preferences,
                data=data,
                q=query,
                language=language,
            )
        if action == "register" and re.search(
            r"\b(register|enrol[l]?|daftar(?:kan)?|sign up|book)\b", lower
        ):
            # Only /resume imports browsing choices into a new enrolment.
            draft = {}
    return {
        "route": action,
        "q": q,
        "ms": ms,
        "fields": fields,
        "state": dict(draft),
        "data": data,
    }


def reply(ctx, en, ms, **extra):
    """Build a consistent bilingual response payload for the current turn."""
    return {
        "result": {
            "answer": choose(ctx, en, ms),
            "mode": ctx["route"],
            "citations": [],
            **extra,
        }
    }


def eligible_plans(data, subjects, count):
    """Filter plans by catalogue coverage and limits, using server-owned prices."""
    return sorted(
        (
            p
            for p in data["plans"]
            if count <= p["limit"] and set(subjects) <= set(p["subjects"])
        ),
        key=lambda p: (Decimal(str(p["price"])), p["limit"], p["name"]),
    )


def recommendation(ctx):
    """Recommend eligible tuition plans without creating a booking."""
    fields, draft, data = ctx["fields"], ctx["state"], ctx["data"]
    subjects = fields.get("subjects") or draft.get("subjects", [])
    count_match = re.search(
        r"\b(\d{1,3}|one|two|three|four|five|six|satu|dua|tiga|empat|lima|enam)"
        r"\s+(?:subjects?|subjek|mata pelajaran)\b",
        ctx["q"].lower(),
    )
    counts = "one two three four five six".split()
    malay_counts = "satu dua tiga empat lima enam".split()
    if count_match and not extract(ctx["q"], data, {})[1].get("subjects"):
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
    en = f"For your selection, I’d start with {details} a month. It’s the lowest-priced fit and covers up to {plan['limit']} subjects."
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
    return reply(ctx, en, ms)


def read(ctx):
    """Answer catalogue and knowledge questions without mutating enrolments."""
    db, user, chat, data = ctx["db"], ctx["user"], ctx["chat"], ctx["data"]
    action = ctx["route"]
    if action in ("primary", "secondary"):
        years = sorted({c["year"] for c in data["classes"]})
        if not years:
            return reply(
                ctx,
                "There are no classes listed at the moment.",
                "Buat masa ini belum ada kelas disenaraikan.",
            )
        label = ", ".join(map(str, years))
        if action == "secondary":
            return reply(
                ctx,
                f"I can see primary classes for Years {label}. There aren’t any secondary classes listed right now.",
                f"Yang tersenarai sekarang ialah kelas sekolah rendah untuk Darjah {label}. Belum ada kelas sekolah menengah dalam jadual.",
            )
        return reply(
            ctx,
            f"Yes! We have primary classes for Years {label}. Which year would you like to look at?",
            f"Ada! Kelas sekolah rendah yang tersenarai ialah Darjah {label}. Nak tengok kelas darjah berapa?",
            year_choices=years,
        )
    if action in ("overview", "subjects"):
        year = ctx["fields"].get("year")
        offered = {c["subject"] for c in data["classes"] if c["year"] == year}
        subjects = ", ".join(
            s["malay" if ctx["ms"] else "name"]
            for s in data["subjects"]
            if not year or s["id"] in offered
        )
        if not subjects:
            return reply(
                ctx,
                "There are no subjects listed at the moment.",
                "Belum ada subjek disenaraikan buat masa ini.",
            )
        if year:
            return reply(
                ctx,
                f"For Year {year}, you can explore {subjects}. Which subjects interest you? You can type several together, like Mathematics and English.",
                f"Untuk Darjah {year}, ada {subjects}. Nak subjek mana? Boleh taip beberapa sekali, contohnya Matematik dan Sains.",
                subject_choices=[
                    f"Y{year} · " + s["malay" if ctx["ms"] else "name"]
                    for s in data["subjects"]
                    if s["id"] in offered
                ][:8],
            )
        return reply(
            ctx,
            f"You can explore {subjects}. Which school year are you looking for?",
            f"Antara subjek yang ditawarkan ialah {subjects}. Nak tengok kelas untuk darjah berapa?",
            year_choices=sorted({c["year"] for c in data["classes"]}),
        )
    if action == "account":
        return reply(
            ctx,
            f"You're signed in as {user.name}. You can enrol a child, view your children or check payment status here.",
            f"Anda dah log masuk sebagai {user.name}. Boleh daftar anak, semak profil anak atau status bayaran di sini.",
        )
    if action == "welcome" and conversation.SALAM.match(ctx["q"]):
        return reply(
            ctx,
            "How can I help with tuition today?",
            "Saya pembantu AI EduFlow. Nak tanya tentang kelas atau yuran?",
        )
    if action == "welcome" and ctx["state"].get("greetings", 0) > 1:
        if ctx["state"]["greetings"] % 2 == 0:
            return reply(
                ctx,
                "Hey again 👋 Shall we look at subjects or compare the monthly plans?",
                "Hai lagi 👋 Nak tengok subjek dulu atau bandingkan pakej bulanan?",
            )
        return reply(
            ctx,
            "Still here 😊 Which class can I help you find?",
            "Saya ada di sini 😊 Nak saya carikan kelas apa?",
        )
    if action in conversation.SOCIAL:
        return reply(ctx, *conversation.SOCIAL[action])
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
    if action in ("plans", "compare"):
        text = "\n".join(
            f"{p['name']} · RM {p['price']} · {p['limit']} "
            + choose(ctx, "subjects", "subjek")
            for p in data["plans"]
            if action == "compare"
            or not ctx["fields"].get("plan")
            or p["id"] == ctx["fields"]["plan"]
        )
        return reply(
            ctx,
            "Here’s how the monthly plans stack up 👇\n" + text,
            "Jom tengok beza yuran dan bilangan subjek setiap bulan 👇\n" + text,
        )
    if action in ("catalogue", "tutors"):
        names = {s["id"]: s["malay" if ctx["ms"] else "name"] for s in data["subjects"]}
        fields = ctx["fields"]
        rows = []
        for c in data["classes"]:
            if fields.get("year") and fields["year"] != c["year"]:
                continue
            if fields.get("subjects") and c["subject"] not in fields["subjects"]:
                continue
            subject = f"{names[c['subject']]} (Y{c['year']})"
            if action == "tutors":
                line = f"{subject} · {c['tutor']}"
            else:
                line = (
                    f"{subject} · {DAYS[c['day']]} {c['start']} · {c['available']} "
                    + choose(ctx, "seats", "tempat")
                )
            rows.append(line)
        if not rows:
            return reply(
                ctx,
                "I couldn’t find a class for that selection. Which other subject shall we check?",
                "Belum jumpa kelas yang sepadan. Nak semak subjek lain?",
            )
        lines = "\n".join(dict.fromkeys(rows))
        if action == "tutors":
            return reply(
                ctx,
                "Here’s who teaches those classes 👇\n" + lines[:3400],
                "Ini cikgu yang mengajar kelas tersebut 👇\n" + lines[:3400],
            )
        return reply(
            ctx,
            "Here are the class times I found 👇\n" + lines[:3400],
            "Ini jadual kelas yang saya jumpa 👇\n" + lines[:3400],
        )
    if action in ("bookings", "schedule"):
        check(user.role == "parent", "Please use your parent account.", 403)
        from .renewals import active

        at = now()
        entries = enrolments(user, db)
        if action == "schedule":
            lessons = sorted(
                (
                    slot["day"],
                    slot["start"],
                    e.snapshot["name"],
                    slot["name"],
                    slot["tutor"],
                )
                for e in entries
                if active(e, at)
                for slot in e.snapshot["classes"]
            )
            days = (
                ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"]
                if ctx["ms"]
                else DAYS
            )
            lines = [
                f"{days[day]} {start} · {name} · {subject} · {tutor}"
                for day, start, name, subject, tutor in lessons
            ]
            if not lines:
                return reply(
                    ctx,
                    "You have no active paid classes yet. Check My bookings for pending payments.",
                    "Belum ada kelas aktif yang telah dibayar. Semak Tempahan saya untuk bayaran tertunggak.",
                )
            title = choose(
                ctx,
                "Your weekly classes (Malaysia time)",
                "Jadual mingguan anda (waktu Malaysia)",
            )
        else:
            lines = [
                f"{e.reference} · {e.snapshot['name']} · {e.snapshot['plan']} · RM {e.amount} · {e.status}"
                for e in entries
            ]
            if not lines:
                return reply(ctx, "You have no bookings yet.", "Belum ada tempahan.")
            title = choose(ctx, "Your bookings", "Tempahan anda")
        answer = title + "\n" + "\n".join(lines)
        return reply(ctx, answer, answer)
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
    """Answer policy questions from retrieved published source passages."""
    result = retrieval.agent.invoke(
        {"db": ctx["db"], "chat": ctx["chat"], "question": ctx["q"]}
    )
    return {
        "result": {
            k: result[k]
            for k in ("answer", "mode", "citations", "tokens")
            if k in result
        }
    }


def prepare(ctx):
    """Validate a booking proposal and ask the user to review its summary."""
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
        """Store a language-matched missing-field question in the booking draft."""
        state["missing"] = key
        chat.state = dict(state)
        return reply(ctx, en, ms)

    family = students_for(db, user)
    if not 2 <= len(state.get("name", "").strip()) <= 70:
        state.pop("name", None)
        return prompt("name", "What is your child’s name?", "Siapakah nama anak anda?")
    matched = [s for s in family if s.name.casefold() == state["name"].casefold()]
    if not state.get("year"):
        return prompt("year", "Which school year (1–6)?", "Darjah berapa (1–6)?")
    if not state.get("subjects"):
        return prompt(
            "subjects",
            "Which subjects? Type one or more together, e.g. Mathematics and English.\n"
            + ", ".join(x["name"] for x in d["subjects"]),
            "Subjek apa? Boleh taip beberapa sekali, contohnya Matematik dan Sains.\n"
            + ", ".join(x["malay"] for x in d["subjects"]),
        )
    options = eligible_plans(d, state["subjects"], len(state["subjects"]))
    package = next((p for p in options if p["id"] == state.get("plan")), None)
    if not package:
        count = len(state["subjects"])
        text = ", ".join(f"{p['name']} (RM {p['price']})" for p in options)
        best = options[0] if options else None
        return prompt(
            "plan",
            (
                f"Recommended: {best['name']} (RM {best['price']}/month). It’s the lowest-priced fit for {count} subject(s) and covers up to {best['limit']}. Choose a plan: "
                + text
                if best
                else "No eligible plan. Please revise the subjects."
            ),
            (
                f"Cadangan: {best['name']} (RM {best['price']}/bulan). Ini pilihan paling murah untuk {count} subjek dan meliputi sehingga {best['limit']} subjek. Pilih pakej: "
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
    """Recheck the proposal and reserve seats after explicit confirmation."""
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
    """Load or create the active persisted conversation for an account."""
    return db.scalar(
        select(Conversation)
        .filter_by(owner=user.id, archived=False)
        .order_by(Conversation.created_at.desc())
        .limit(1)
    )


def respond(db, user, q, channel="web"):
    """Persist one chat turn and run the shared assistant graph."""
    throttle("chat:" + user.id, 40)
    check(q.strip() and len(q) <= 1600, "Message must contain 1–1600 characters.", 422)
    if conversation.sensitive(q):
        return {
            **conversation.protected(),
            "question": "[private]",
            "id": secrets.token_hex(16),
        }
    begin = time.perf_counter()
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    chat = current_chat(db, user)
    # A plain /start is a new consultation, not a repeated greeting.
    # Archive the old conversation so retrieval cannot reuse its turns.
    # This only discards unfinished chat state, never settled business data.
    if q.strip().casefold() == "/start" and chat:
        chat.archived = True
        chat.state = {}
        chat = None
    if not chat:
        chat = Conversation(owner=user.id, title="Family tuition", state={})
        db.add(chat)
        db.flush()
    # Include classification, retrieval generation and translation in one turn.
    with get_usage_metadata_callback() as meter:
        outcome = agent.invoke(
            {"user": user, "db": db, "q": q.strip(), "chat": chat, "channel": channel},
            {"recursion_limit": 6},
        )
        result = conversation.localize(outcome["result"], outcome.get("language"))
    usage = {
        model: {
            "prompt": counts["input_tokens"],
            "cached": (counts.get("input_token_details") or {}).get("cache_read", 0),
            "output": counts["output_tokens"],
        }
        for model, counts in meter.usage_metadata.items()
    }
    result = conversation.greet(result, q)
    turn = Turn(
        conversation=chat.id,
        channel=channel,
        question="Confirm" if q.startswith("/confirm ") else q,
        answer=result["answer"],
        mode=result["mode"],
        citations=result["citations"],
        reference=result.get("reference"),
        latency_ms=int(1000 * (time.perf_counter() - begin)),
        tokens=sum(v["prompt"] + v["output"] for v in usage.values())
        or result.get("tokens", 0),
        usage=usage,
    )
    db.add(turn)
    commit(db)
    return {**result, "question": turn.question, "id": turn.id}


@router.post("/chat/messages")
def message(data: Message, user: Actor, db: DB):
    """Handle a signed-in user's chat message."""
    return respond(db, user, data.question)


@router.get("/chat/conversations")
def history(user: Actor, db: DB):
    """Return the active conversation and its unexpired confirmation proposal."""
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
        "messages": [
            {
                c.name: getattr(t, c.name)
                for c in Turn.__table__.columns
                if c.name != "usage"
            }
            for t in turns
        ],
        "confirm": chat.state.get("code")
        if chat.state.get("deadline", 0) > now().timestamp()
        else None,
        "confirmation_deadline": chat.state.get("deadline"),
        "confirmation_summary": chat.state.get("summary"),
        "server_time": now().timestamp(),
    }


@router.post("/chat/reset")
def reset(user: Actor, db: DB):
    """Archive the current chat and start a clean conversation."""
    db.scalar(select(User.id).filter_by(id=user.id).with_for_update())
    chat = current_chat(db, user)
    if chat:
        chat.archived = True
        chat.state = {}
        commit(db)
    return {"ok": True}
