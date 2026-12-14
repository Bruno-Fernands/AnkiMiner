"""Sync API: clients push their changes and pull everyone else's (their other PCs').

Concurrency: a push locks the user's row, so one user's pushes run one at a time and their seq
numbers commit in order. Without that, a pull could see seq 11 before seq 10 commits, move its
cursor past 10 and never get it."""
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel, Field, JsonValue, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentUser, SessionDep
from .models import Record

router = APIRouter(prefix="/sync", tags=["sync"])
MAX_CHANGES = 1000
MAX_CLOCK_AHEAD = timedelta(days=1)


class WordStatus(BaseModel):
    status: Literal["known", "learning", "unknown", "ignored"]


class WatchSession(BaseModel):
    started_at: AwareDatetime
    seconds: float = Field(ge=0, le=24 * 3600)


class Card(BaseModel):
    created_at: AwareDatetime
    word: str = Field(min_length=1, max_length=64)
    anki_note_id: int | None = None


class Media(BaseModel):
    kind: Literal["file", "youtube"]
    title: str = Field(max_length=500)
    position: float = Field(ge=0)
    duration: float = Field(ge=0)
    last_opened: AwareDatetime


class Setting(BaseModel):
    value: JsonValue

    @field_validator("value")
    @classmethod
    def small(cls, value):
        if len(json.dumps(value)) > 64_000:
            raise ValueError("setting too large")
        return value


COLLECTIONS: dict[str, type[BaseModel]] = {
    "word_status": WordStatus,  # key: the word
    "watch_session": WatchSession,  # key: a UUID made by the client
    "card": Card,  # key: a UUID made by the client
    "media": Media,  # key: the media key (file path or YouTube URL)
    "setting": Setting,  # key: the setting's name
}


class Change(BaseModel):
    collection: Literal["word_status", "watch_session", "card", "media", "setting"]
    key: str = Field(min_length=1, max_length=512)
    updated_at: AwareDatetime
    deleted: bool = False
    data: dict | None = None

    @model_validator(mode="after")
    def check(self):
        if self.updated_at > datetime.now(UTC) + MAX_CLOCK_AHEAD:
            raise ValueError("updated_at is in the future: check this computer's clock")
        # a far-future time would win every conflict forever
        self.data = None if self.deleted else COLLECTIONS[self.collection].model_validate(self.data).model_dump(mode="json")
        return self


class PushIn(BaseModel):
    changes: list[Change] = Field(max_length=MAX_CHANGES)


class PushOut(BaseModel):
    accepted: int  # changes that won; the rest were older than what the server had
    seq: int


class PulledChange(Change):
    seq: int


class PullOut(BaseModel):
    changes: list[PulledChange]
    next: int  # pass as `since` next time
    more: bool  # pull again right away
    server_seq: int  # if a client's cursor is past this, the server was restored: pull from 0


@router.post("/push")
def push(body: PushIn, user: CurrentUser, session: SessionDep) -> PushOut:
    session.refresh(user, with_for_update=True)
    accepted = 0
    for change in body.changes:
        user.sync_seq += 1
        stmt = insert(Record).values(user_id=user.id, seq=user.sync_seq, **change.model_dump())
        stmt = stmt.on_conflict_do_update(
            index_elements=[Record.user_id, Record.collection, Record.key],
            set_={c: stmt.excluded[c] for c in ("data", "deleted", "updated_at", "seq")},
            where=Record.updated_at < stmt.excluded.updated_at,  # newest edit wins; a retried push is a no-op
        )
        accepted += session.execute(stmt.returning(Record.seq)).first() is not None  # no row: it lost
    session.commit()
    return PushOut(accepted=accepted, seq=user.sync_seq)


@router.get("/pull")
def pull(user: CurrentUser, session: SessionDep,
         since: Annotated[int, Query(ge=0)] = 0,
         limit: Annotated[int, Query(ge=1, le=MAX_CHANGES)] = MAX_CHANGES) -> PullOut:
    rows = session.scalars(select(Record).where(Record.user_id == user.id, Record.seq > since)
                           .order_by(Record.seq).limit(limit + 1)).all()
    page = rows[:limit]
    return PullOut(
        changes=[PulledChange.model_construct(collection=r.collection, key=r.key, updated_at=r.updated_at,
                                              deleted=r.deleted, data=r.data, seq=r.seq) for r in page],
        next=page[-1].seq if page else since,
        more=len(rows) > limit,
        server_seq=user.sync_seq,
    )
