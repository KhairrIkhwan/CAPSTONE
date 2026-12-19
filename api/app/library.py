"""Validate knowledge uploads and manage searchable source documents."""

from io import BytesIO

from fastapi import APIRouter, Form, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy import select

from .auth import Actor, throttle
from .db import DB
from .models import Collection, Source
from .retrieval import index
from .tuition import Staff, audit

router = APIRouter(tags=["Knowledge"])


def extract(file):
    """Extract text from a supported upload before indexing it as a source."""
    content = file.file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(413, "File exceeds 5 MB")
    kind = (file.filename or "").lower().split(".")[-1]
    try:
        if kind == "pdf":
            pdf = PdfReader(BytesIO(content))
            if len(pdf.pages) > 100:
                raise ValueError()
            text = "\n\n".join(page.extract_text() for page in pdf.pages)
        elif kind in ("md", "txt"):
            text = content.decode("utf-8-sig")
        else:
            raise ValueError()
        return kind, text
    except Exception:
        raise HTTPException(
            422, "Use a text-based PDF up to 100 pages, Markdown or UTF-8 text."
        )


@router.get("/knowledge/documents")
def articles(user: Actor, db: DB):
    """List documents visible to the requesting account or public visitors."""
    documents = select(Source).where(Source.active)
    if user.role == "parent":
        documents = documents.where(Source.scope.in_(["family", "public"]))
    return db.scalars(documents.order_by(Source.created_at.desc())).all()


@router.post("/knowledge/documents", status_code=201)
def publish(
    user: Staff,
    db: DB,
    title: str = Form(min_length=2, max_length=120),
    body: str = Form(""),
    public: bool = Form(False),
    file: UploadFile | None = None,
):
    """Store an uploaded document and index its text for assistant retrieval."""
    throttle("upload:" + user.id, 12)
    kind, text = extract(file) if file else ("note", body)
    if not 1 <= len(text.strip()) <= 120000 or "\x00" in text:
        raise HTTPException(422, "Add readable text between 1 and 120,000 characters.")
    folder = db.scalar(select(Collection).filter_by(owner=user.id))
    if not folder:
        folder = Collection(owner=user.id, name="Tuition", color=0)
        db.add(folder)
        db.flush()
    src = Source(
        owner=user.id,
        collection=folder.id,
        title=title.strip(),
        body=text.strip(),
        kind=kind,
        scope="public" if public else "family",
    )
    index(db, src)
    audit(db, user, None, "Published " + title)
    db.commit()
    return src


@router.delete("/knowledge/documents/{key}")
def remove(key: str, user: Staff, db: DB):
    """Remove a staff-owned document and its indexed passages."""
    src = db.get(Source, key)
    if not src:
        raise HTTPException(404)
    audit(db, user, None, "Removed " + src.title)
    src.active = False
    db.commit()
    return {"ok": True}


@router.post("/knowledge/reindex")
def reindex(user: Staff, db: DB):
    """Rebuild passages after the embedding model or source text changes."""
    from sqlalchemy import delete

    from .models import Passage

    db.execute(delete(Passage))
    for src in db.scalars(select(Source).where(Source.active)):
        index(db, src)
    audit(db, user, None, "Reindexed tuition documents")
    db.commit()
    return {"ok": True}
