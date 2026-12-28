"""Classroom mode: a class code and, per question, how many times each choice was picked. Written mostly by an AI coding assistant (Anthropic Claude).

Pipeline stage: EXPLAIN (teaching only; nothing scientific is computed or changed).
Inputs : a random class code and a choice number. No request body, no name, no account, no typed text.
Outputs: counts per choice; percentages only from MIN_FOR_PERCENT answers.

Everything is held in memory and deleted after LIFETIME_S (24 hours), or at once when the server restarts.
OFF unless HIPPARCHUS_CLASSROOM=1: every route here then answers 404 and the page offers no button.
"""
from __future__ import annotations

import os
import secrets
import threading
import time
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from hipparchus.errors import CodedHTTPException
from hipparchus.guard import environment_flag


def enabled() -> bool:
    return environment_flag(os.environ, "HIPPARCHUS_CLASSROOM")


def _require_enabled() -> None:
    """Runs before the parameters are checked, so a server with classroom mode off answers 404 to anything."""
    if not enabled():
        raise CodedHTTPException(404, "classroom_off", "Classroom mode is not turned on on this server.")


router = APIRouter(tags=["classroom"], dependencies=[Depends(_require_enabled)])

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I: the code is read aloud and typed
CODE_LENGTH = 6
QUESTIONS = ("before", "case", "after")
CHOICES = 3
LIFETIME_S = 24 * 3600
MIN_FOR_PERCENT = 10
MAX_ROOMS = 500
MAX_ANSWERS = 200                                  # per question: a class, not a crowd

_rooms: dict[str, dict] = {}
_lock = threading.Lock()
_clock = time.monotonic


class Counts(BaseModel):
    n: int
    counts: list[int]
    percent: list[int] | None      # None under MIN_FOR_PERCENT answers


class ClassState(BaseModel):
    code: str
    expires_in_s: int
    min_for_percent: int
    questions: dict[str, Counts]


def _purge() -> None:
    now = _clock()
    for code in [c for c, r in _rooms.items() if now - r["made"] >= LIFETIME_S]:
        del _rooms[code]


def _delete_later(code: str, room: dict) -> None:
    """Deletes the class when its time is up even if nobody asks for anything again."""
    def delete() -> None:
        with _lock:
            if _rooms.get(code) is room:
                del _rooms[code]
    timer = threading.Timer(LIFETIME_S, delete)
    timer.daemon = True
    timer.start()


def _room(code: str) -> dict:
    room = _rooms.get(code)
    if room is None:
        raise CodedHTTPException(404, "no_such_class", "There is no class with this code. A class is deleted after 24 hours or when the server restarts.")
    return room


def _public(code: str, room: dict) -> dict:
    questions = {}
    for q in QUESTIONS:
        counts = room["counts"][q]
        n = sum(counts)
        questions[q] = {"n": n, "counts": list(counts), "percent": [round(100 * c / n) for c in counts] if n >= MIN_FOR_PERCENT else None}
    return {"code": code, "expires_in_s": max(0, int(LIFETIME_S - (_clock() - room["made"]))), "min_for_percent": MIN_FOR_PERCENT, "questions": questions}


@router.post("/class", response_model=ClassState, summary="Start a class", description="Makes a random class code. It is kept in memory for 24 hours.")
def start(response: Response) -> dict:
    response.headers["cache-control"] = "no-store"
    with _lock:
        _purge()
        if len(_rooms) >= MAX_ROOMS:
            raise CodedHTTPException(503, "classes_full", "Too many classes are open on this server; try again later.")
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        while code in _rooms:
            code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        room = _rooms[code] = {"made": _clock(), "counts": {q: [0] * CHOICES for q in QUESTIONS}}
        _delete_later(code, room)
        return _public(code, room)


@router.get("/class/{code}", response_model=ClassState, summary="A class's counts", description="How many times each choice was picked. Percentages appear from 10 answers to a question.")
def show(code: str, response: Response) -> dict:
    response.headers["cache-control"] = "no-store"
    with _lock:
        _purge()
        return _public(code, _room(code))


@router.post("/class/{code}/answer", response_model=ClassState, summary="Count one answer", description="Adds one to the count of a choice. Nothing about who answered is stored.")
def answer(code: str, response: Response, q: Literal["before", "case", "after"], choice: int = Query(..., ge=0, lt=CHOICES)) -> dict:
    response.headers["cache-control"] = "no-store"
    with _lock:
        _purge()
        room = _room(code)
        if sum(room["counts"][q]) >= MAX_ANSWERS:
            raise CodedHTTPException(409, "class_full", "This question already has the most answers a class can give.")
        room["counts"][q][choice] += 1
        return _public(code, room)
