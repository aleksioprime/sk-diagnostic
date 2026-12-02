"""Одноразовый QR-код и сессия для одной именной попытки."""

import re
from datetime import datetime, timedelta
from hmac import compare_digest
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sk_common.audit import record
from sk_common.deps import Db
from sk_common.security import hash_secret, new_secret, now_utc

from app.core.config import settings
from app.modules.attempts import service
from app.modules.attempts.models import STATUS_SUBMITTED, Attempt
from app.modules.attempts.router import attempt_out
from app.modules.attempts.schemas import AnswerIn, AnswerOut, MyAttemptOut, StartIn
from app.modules.staff.permissions import PsychologistUser

PREFIX = '/v1/personal-attempts'
router = APIRouter(prefix=PREFIX, tags=['personal attempts'])
management_router = APIRouter(prefix='/v1/attempts', tags=['psychologists'])
COOKIE = 'skd_personal'
TOKEN_PATTERN = re.compile(r'[A-Za-z0-9_-]{43}')
CODE_AGE = timedelta(hours=1)
SESSION_AGE = timedelta(hours=8)
NO_STORE = {'Cache-Control': 'no-store'}


class CodeIn(BaseModel):
    code: str = Field(max_length=64)


class CodeOut(BaseModel):
    code: str
    expires_at: datetime


def _unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND, 'Личный QR-код недоступен. Попросите психолога выдать новый.', NO_STORE
    )


def _valid(key: str, stored_hash: str | None) -> bool:
    return bool(stored_hash and TOKEN_PATTERN.fullmatch(key) and compare_digest(stored_hash, hash_secret(key)))


def _access_until(attempt: Attempt, duration: timedelta) -> datetime:
    expiry = now_utc() + duration
    deadline = attempt.assignment.closes_at
    return min(expiry, deadline) if deadline else expiry


@management_router.post('/{attempt_id}/personal-access', response_model=CodeOut, summary='Выдать личный QR-код')
async def issue(attempt_id: int, db: Db, user: PsychologistUser, response: Response) -> CodeOut:
    attempt = await service.find_attempt(db, attempt_id, lock=True)
    if attempt is None or attempt.person is None or not attempt.person.is_active:
        raise _unavailable()
    if attempt.status == STATUS_SUBMITTED or not service.assignment_is_open(attempt.assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Личный QR-код можно выдать для открытой попытки', NO_STORE)
    code = new_secret()
    expires_at = _access_until(attempt, CODE_AGE)
    attempt.personal_code_hash = hash_secret(code)
    attempt.personal_session_hash = None
    attempt.personal_access_until = expires_at
    record(db, 'attempt.personal_access.issue', 'attempt', attempt.id, user.id)
    await db.commit()
    response.headers.update(NO_STORE)
    return CodeOut(code=code, expires_at=expires_at)


@management_router.delete('/{attempt_id}/personal-access', status_code=204, summary='Отозвать личный QR-код')
async def revoke(attempt_id: int, db: Db, user: PsychologistUser) -> Response:
    attempt = await service.find_attempt(db, attempt_id, lock=True)
    if attempt is None or attempt.person_id is None:
        raise _unavailable()
    attempt.personal_code_hash = None
    attempt.personal_session_hash = None
    attempt.personal_access_until = None
    record(db, 'attempt.personal_access.revoke', 'attempt', attempt.id, user.id)
    await db.commit()
    return Response(status_code=204, headers=NO_STORE)


async def _check_access(attempt_id: int, db: Db, *, lock: bool) -> Attempt:
    attempt = await service.find_attempt(db, attempt_id, lock=lock)
    if (
        attempt is None
        or attempt.person is None
        or not attempt.person.is_active
        or attempt.personal_access_until is None
        or attempt.personal_access_until <= now_utc()
    ):
        raise _unavailable()
    return attempt


@router.post('/{attempt_id}/redeem', response_model=MyAttemptOut, summary='Активировать личный QR-код')
async def redeem(attempt_id: int, payload: CodeIn, response: Response, db: Db) -> MyAttemptOut:
    attempt = await _check_access(attempt_id, db, lock=True)
    if not _valid(payload.code, attempt.personal_code_hash):
        raise _unavailable()
    if attempt.status == STATUS_SUBMITTED or not service.assignment_is_open(attempt.assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Диагностика уже завершена или закрыта', NO_STORE)
    session_key = new_secret()
    attempt.personal_code_hash = None
    attempt.personal_session_hash = hash_secret(session_key)
    attempt.personal_access_until = _access_until(attempt, SESSION_AGE)
    await db.commit()
    response.headers.update(NO_STORE)
    response.set_cookie(
        COOKIE,
        session_key,
        max_age=max(0, int((attempt.personal_access_until - now_utc()).total_seconds())),
        path=f'/api{PREFIX}/{attempt_id}',
        httponly=True,
        secure=settings.cookie_secure,
        samesite='lax',
    )
    return attempt_out(attempt)


async def _session_attempt(attempt_id: int, request: Request, db: Db, *, lock: bool) -> Attempt:
    key = request.cookies.get(COOKIE, '')
    if not TOKEN_PATTERN.fullmatch(key):
        raise _unavailable()
    attempt = await _check_access(attempt_id, db, lock=lock)
    if not _valid(key, attempt.personal_session_hash):
        raise _unavailable()
    if not service.assignment_is_open(attempt.assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Диагностика закрыта', NO_STORE)
    return attempt


async def _write_attempt(attempt_id: int, request: Request, db: Db, response: Response) -> Attempt:
    response.headers.update(NO_STORE)
    return await _session_attempt(attempt_id, request, db, lock=True)


WritableAttempt = Annotated[Attempt, Depends(_write_attempt)]


@router.get('/{attempt_id}', response_model=MyAttemptOut, summary='Моя попытка по личному QR-коду')
async def get_personal_attempt(attempt_id: int, request: Request, response: Response, db: Db) -> MyAttemptOut:
    attempt = await _session_attempt(attempt_id, request, db, lock=False)
    response.headers.update(NO_STORE)
    return attempt_out(attempt)


@router.post('/{attempt_id}/start', response_model=MyAttemptOut, summary='Начать попытку по личному QR-коду')
async def start(attempt: WritableAttempt, payload: StartIn, db: Db) -> MyAttemptOut:
    await service.start(db, attempt, payload.birth_date, personal=True)
    await db.commit()
    return attempt_out(attempt)


@router.put(
    '/{attempt_id}/answers/{question_id}', response_model=AnswerOut, summary='Сохранить ответ по личному QR-коду'
)
async def save_answer(attempt: WritableAttempt, question_id: int, payload: AnswerIn, db: Db) -> AnswerOut:
    answer = await service.save_answer(db, attempt, question_id, payload)
    await db.commit()
    await db.refresh(answer, ['ranking'])
    return AnswerOut.model_validate(answer)


@router.post('/{attempt_id}/submit', status_code=204, summary='Завершить попытку по личному QR-коду')
async def submit(attempt: WritableAttempt, db: Db) -> Response:
    await service.submit(db, attempt)
    await db.commit()
    return Response(status_code=204, headers=NO_STORE)
