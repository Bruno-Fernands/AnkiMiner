from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import auth, sync
from .db import get_session

app = FastAPI(title="AnkiMiner sync server")
app.include_router(auth.router)
app.include_router(sync.router)

SessionDep = Annotated[Session, Depends(get_session)]


@app.get("/health")
def health(session: SessionDep) -> dict:
    """For Docker's healthcheck and for the app's "server reachable?" check."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "database unavailable")
    return {"status": "ok"}
