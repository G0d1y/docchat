import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

import numpy
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field, HttpUrl

from . import answer as answering
from . import documents
from .config import Config, from_env
from .db import open_pool
from .model import ModelDown, open_model

HERE = Path(__file__).parent
PANEL = HERE.parent / "web" / "out"
log = logging.getLogger("docchat")


# PostgreSQL cannot store this one letter. Left in, it would break the bookkeeping after an answer, so its tokens were never counted.
Str = Annotated[str, BeforeValidator(lambda v: v.replace("\0", "") if isinstance(v, str) else v)]


class NewSite(BaseModel):
    name: Str = Field(min_length=1, max_length=80)
    origin: str = Field(pattern=r"^https?://[a-zA-Z0-9.-]+(:\d+)?$")


class Text(BaseModel):
    title: Str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=50_000)
    url: HttpUrl | None = None


class Question(BaseModel):
    question: Str = Field(min_length=2, max_length=500)
    conversation: UUID | None = None


class Contact(BaseModel):
    conversation: UUID
    contact: Str = Field(min_length=5, max_length=100)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Limiter:
    # shortcut: counts inside this one process; move it to Redis when you run several.
    def __init__(self, per_minute: int):
        self.per_minute, self.seen, self.lock = per_minute, defaultdict(deque), threading.Lock()

    def allow(self, who: str) -> bool:
        now = time.monotonic()
        with self.lock:
            if len(self.seen) > 10_000:
                self.seen = defaultdict(deque, {k: v for k, v in self.seen.items() if v and v[-1] > now - 60})
            times = self.seen[who]
            while times and times[0] <= now - 60:
                times.popleft()
            if len(times) >= self.per_minute:
                return False
            times.append(now)
            return True


def create_app(config: Config, model=None) -> FastAPI:
    model = model or open_model(config)
    pool = open_pool(config)
    limiter = Limiter(config.questions_per_minute)
    stopped = threading.Event()

    def forget_old_conversations():
        while True:
            try:
                with pool.connection() as db:
                    db.execute("DELETE FROM conversations WHERE created_at < now() - make_interval(days => %s)", (config.keep_days,))
            except Exception:
                log.exception("Could not delete old conversations, trying again tomorrow")
            if stopped.wait(86_400):
                return

    @asynccontextmanager
    async def lifespan(_):
        threading.Thread(target=forget_old_conversations, daemon=True).start()
        yield
        stopped.set()
        pool.close()

    app = FastAPI(title="DocChat", lifespan=lifespan)

    # ---- Who is asking

    def admin(x_admin_key: Annotated[str, Header()] = ""):
        if not hmac.compare_digest(x_admin_key.encode(), config.admin_key.encode()):
            raise HTTPException(401)

    def owner(authorization: Annotated[str, Header()] = "") -> dict:
        with pool.connection() as db:
            site = db.execute("SELECT id, name, origin FROM sites WHERE key_hash = %s", (hash_key(authorization.removeprefix("Bearer ")),)).fetchone()
        if not site:
            raise HTTPException(401, "کلید درست نیست")
        return site

    def visitor(site_id: UUID, request: Request, response: Response) -> dict:
        with pool.connection() as db:
            site = db.execute("SELECT id, name, origin FROM sites WHERE id = %s", (site_id,)).fetchone()
        own_page = str(request.base_url).rstrip("/")
        # Browsers always tell the truth about the origin. Scripts can lie, so there is also a rate limit and a daily budget.
        if not site or request.headers.get("origin") not in (site["origin"], own_page):
            raise HTTPException(403)
        response.headers["Access-Control-Allow-Origin"] = request.headers["origin"]
        response.headers["Vary"] = "Origin"
        return site

    Owner = Annotated[dict, Depends(owner)]
    Visitor = Annotated[dict, Depends(visitor)]

    # ---- Admin

    @app.post("/api/sites", status_code=201, dependencies=[Depends(admin)])
    def add_site(site: NewSite):
        key = secrets.token_urlsafe(32)
        with pool.connection() as db:
            row = db.execute("INSERT INTO sites (name, origin, key_hash) VALUES (%s, %s, %s) RETURNING id",
                             (site.name, site.origin, hash_key(key))).fetchone()
        return {"id": row["id"], "key": key}  # the key is shown once and only its hash is kept

    # ---- Owner of a site

    def store(site: dict, name: str, title: str, url: str | None, pages: list) -> None:
        chunks = documents.split(pages)
        if len(chunks) > documents.MAX_CHUNKS:
            raise HTTPException(413, "این سند خیلی بلند است؛ چند تکه‌اش کن")
        try:
            vectors = model.embed([f"{title}\n{text}" for _, text in chunks])
        except ModelDown:
            raise HTTPException(503, "سرویس هوش مصنوعی جواب نمی‌دهد؛ کمی بعد دوباره امتحان کن")
        # One transaction: visitors see the old version or the new one, never half of it.
        with pool.connection() as db:
            document = db.execute(
                """INSERT INTO documents (site_id, name, title, url) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (site_id, name) DO UPDATE SET title = excluded.title, url = excluded.url, updated_at = now()
                   RETURNING id""", (site["id"], name, title, url)).fetchone()["id"]
            db.execute("DELETE FROM chunks WHERE document_id = %s", (document,))
            with db.cursor() as cursor:
                cursor.executemany("INSERT INTO chunks (document_id, page, text, embedding) VALUES (%s, %s, %s, %s)",
                                   [(document, page, text, numpy.array(vector)) for (page, text), vector in zip(chunks, vectors, strict=True)])

    @app.get("/api/site")
    def my_site(site: Owner):
        with pool.connection() as db:
            used = db.execute("SELECT tokens FROM usage WHERE site_id = %s AND day = current_date", (site["id"],)).fetchone()
        return site | {"tokens_today": used["tokens"] if used else 0, "daily_tokens": config.daily_tokens, "demo": not config.llm_url}

    @app.get("/api/documents")
    def list_documents(site: Owner):
        with pool.connection() as db:
            return db.execute("""SELECT d.name, d.title, d.updated_at, count(c.id) AS chunks FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
                                 WHERE d.site_id = %s GROUP BY d.id ORDER BY d.updated_at DESC LIMIT 500""", (site["id"],)).fetchall()

    @app.post("/api/documents", status_code=204)
    def upload(site: Owner, file: UploadFile):
        data = file.file.read(documents.MAX_BYTES + 1)
        if len(data) > documents.MAX_BYTES:
            raise HTTPException(413, "فایل باید کوچک‌تر از ۵ مگابایت باشد")
        name = (file.filename or "")[-200:]
        try:
            pages = documents.read(name, data)
        except documents.UnreadableDocument as error:
            raise HTTPException(400, str(error))
        store(site, name, name, None, pages)

    @app.put("/api/documents/{name}", status_code=204)
    def put_text(site: Owner, name: str, body: Text):
        """For other programs, such as a shop that sends its products."""
        text = documents.clean(body.text)
        if not text:
            raise HTTPException(400, "متن خالی است")
        store(site, name[:200], body.title, str(body.url) if body.url else None, [(None, text)])

    @app.delete("/api/documents/{name}", status_code=204)
    def delete_document(site: Owner, name: str):
        with pool.connection() as db:
            if not db.execute("DELETE FROM documents WHERE site_id = %s AND name = %s", (site["id"], name)).rowcount:
                raise HTTPException(404)

    @app.get("/api/report")
    def report(site: Owner):
        with pool.connection() as db:
            unanswered = db.execute(
                """SELECT lower(m.question) AS question, count(*) AS times FROM messages m JOIN conversations c ON c.id = m.conversation_id
                   WHERE c.site_id = %s AND NOT m.answered AND m.created_at > now() - interval '30 days'
                   GROUP BY 1 ORDER BY times DESC, max(m.created_at) DESC LIMIT 50""", (site["id"],)).fetchall()
            waiting = db.execute(
                """SELECT c.contact, c.created_at, (SELECT m.question FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS question
                   FROM conversations c WHERE c.site_id = %s AND c.contact IS NOT NULL ORDER BY c.created_at DESC LIMIT 50""", (site["id"],)).fetchall()
            totals = db.execute(
                """SELECT count(*) AS questions, count(*) FILTER (WHERE m.answered) AS answered FROM messages m
                   JOIN conversations c ON c.id = m.conversation_id WHERE c.site_id = %s AND m.created_at > now() - interval '30 days'""",
                (site["id"],)).fetchone()
        return totals | {"unanswered": unanswered, "waiting": waiting}

    # ---- Visitor of the site

    @app.options("/public/{site_id}/{rest:path}")
    def preflight(site: Visitor, response: Response):
        response.headers["Access-Control-Allow-Headers"] = "content-type"
        response.headers["Access-Control-Max-Age"] = "600"

    @app.post("/public/{site_id}/chat")
    def chat(site: Visitor, body: Question, request: Request, response: Response):
        if not limiter.allow(request.client.host if request.client else "?"):
            raise HTTPException(429, "خیلی سریع بود. یک دقیقه‌ی دیگر بپرس", headers=dict(response.headers))
        with pool.connection() as db:
            used = db.execute("SELECT tokens FROM usage WHERE site_id = %s AND day = current_date", (site["id"],)).fetchone()
            if used and used["tokens"] >= config.daily_tokens:
                raise HTTPException(429, "سقف سؤال‌های امروز پر شده است", headers=dict(response.headers))
            conversation = body.conversation and db.execute(
                "SELECT id FROM conversations WHERE id = %s AND site_id = %s", (body.conversation, site["id"])).fetchone()
            conversation = conversation or db.execute("INSERT INTO conversations (site_id) VALUES (%s) RETURNING id", (site["id"],)).fetchone()
            history = db.execute("SELECT question, answer FROM messages WHERE conversation_id = %s AND answered ORDER BY id DESC LIMIT 3",
                                 (conversation["id"],)).fetchall()[::-1]
            try:
                found = answering.search(db, model, site["id"], body.question)
            except ModelDown:
                raise HTTPException(503, "الان نمی‌توانم جواب بدهم؛ کمی بعد دوباره بپرس", headers=dict(response.headers))

        def events():
            def event(kind: str, data) -> str:
                return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

            result = answering.Answer()
            yield event("start", {"conversation": str(conversation["id"])})
            try:
                for part in answering.write(model, site["name"], body.question, history, found, config.min_score, result):
                    yield event("text", part)
                shown = {(s.title, s.page): {"title": s.title, "page": s.page, "url": s.url} for s in result.sources}
                yield event("done", {"answered": result.answered, "sources": list(shown.values())[:3]})
            except ModelDown:
                result.answered = False
                yield event("failed", "وسط جواب ارتباط قطع شد؛ دوباره بپرس")
            finally:
                # Also when the visitor closes the page halfway: the tokens are spent anyway.
                with pool.connection() as db:
                    db.execute("INSERT INTO messages (conversation_id, question, answer, answered) VALUES (%s, %s, %s, %s)",
                               (conversation["id"], body.question, result.text, result.answered))
                    db.execute("""INSERT INTO usage (site_id, tokens) VALUES (%s, %s)
                                  ON CONFLICT (site_id, day) DO UPDATE SET tokens = usage.tokens + excluded.tokens""", (site["id"], result.usage.tokens))

        return StreamingResponse(events(), media_type="text/event-stream", headers=dict(response.headers) | {"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.post("/public/{site_id}/contact", status_code=204)
    def ask_human(site: Visitor, body: Contact):
        with pool.connection() as db:
            if not db.execute("UPDATE conversations SET contact = %s WHERE id = %s AND site_id = %s", (body.contact, body.conversation, site["id"])).rowcount:
                raise HTTPException(404)

    @app.get("/widget.js")
    def widget():
        return FileResponse(HERE / "widget.js", media_type="text/javascript", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/vazirmatn.woff2")
    def font():
        # A font on another website is only loaded with this permission.
        return FileResponse(HERE / "vazirmatn.woff2", media_type="font/woff2", headers={"Cache-Control": "public, max-age=31536000", "Access-Control-Allow-Origin": "*"})

    if PANEL.is_dir():
        app.mount("/", StaticFiles(directory=PANEL, html=True))
    return app


def main() -> FastAPI:
    return create_app(from_env())
