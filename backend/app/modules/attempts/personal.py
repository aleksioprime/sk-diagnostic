"""Одноразовый QR-код и сессия для одной именной попытки."""

import re
from base64 import urlsafe_b64encode
from datetime import datetime, timedelta
from hmac import compare_digest, digest
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sk_common.audit import record
from sk_common.deps import Db
from sk_common.people.models import Person
from sk_common.security import hash_secret, new_secret, now_utc
from sqlalchemy import select
from sqlalchemy.orm import raiseload

from app.core.config import settings
from app.modules.attempts import service
from app.modules.attempts.models import STATUS_SUBMITTED, Assignment, Attempt
from app.modules.attempts.router import attempt_out
from app.modules.attempts.schemas import AnswerIn, AnswerOut, MyAttemptOut, StartIn
from app.modules.staff.permissions import PsychologistUser

PREFIX = '/v1/personal-attempts'
router = APIRouter(prefix=PREFIX, tags=['personal attempts'])
management_router = APIRouter(prefix='/v1', tags=['psychologists'])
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


class PrintCode(CodeOut):
    attempt_id: int
    full_name: str


class PrintCodesOut(BaseModel):
    codes: list[PrintCode]
    expires_at: datetime
    active_sessions: int
    unavailable_codes: int


def _unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND, 'Личный QR-код недоступен. Попросите психолога выдать новый.', NO_STORE
    )


def _valid(key: str, stored_hash: str | None) -> bool:
    return bool(stored_hash and TOKEN_PATTERN.fullmatch(key) and compare_digest(stored_hash, hash_secret(key)))


def _access_until(assignment: Assignment, duration: timedelta) -> datetime:
    expiry = now_utc() + duration
    deadline = assignment.closes_at
    return min(expiry, deadline) if deadline else expiry


def _derive_code(attempt_id: int, seed: str) -> str:
    message = f'sk-diagnostic:personal-code:v1:{attempt_id}:{seed}'.encode('ascii')
    signature = digest(settings.secret_key.encode(), message, 'sha256')
    return urlsafe_b64encode(signature).rstrip(b'=').decode('ascii')


def _issue_code(attempt: Attempt, expires_at: datetime) -> str:
    seed = new_secret()
    code = _derive_code(attempt.id, seed)
    attempt.personal_code_seed = seed
    attempt.personal_code_hash = hash_secret(code)
    attempt.personal_session_hash = None
    attempt.personal_access_until = expires_at
    return code


@management_router.post(
    '/attempts/{attempt_id}/personal-access', response_model=CodeOut, summary='Выдать личный QR-код'
)
async def issue(attempt_id: int, db: Db, user: PsychologistUser, response: Response) -> CodeOut:
    attempt = await service.find_attempt(db, attempt_id, lock=True)
    if attempt is None or attempt.person is None or not attempt.person.is_active:
        raise _unavailable()
    if attempt.status == STATUS_SUBMITTED or not service.assignment_is_open(attempt.assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Личный QR-код можно выдать для открытой попытки', NO_STORE)
    expires_at = _access_until(attempt.assignment, CODE_AGE)
    code = _issue_code(attempt, expires_at)
    record(db, 'attempt.personal_access.issue', 'attempt', attempt.id, user.id)
    await db.commit()
    response.headers.update(NO_STORE)
    return CodeOut(code=code, expires_at=expires_at)


@management_router.post(
    '/assignments/{assignment_id}/personal-access',
    response_model=PrintCodesOut,
    summary='Подготовить QR для печати',
)
async def issue_print_codes(assignment_id: int, db: Db, user: PsychologistUser, response: Response) -> PrintCodesOut:
    assignment = await db.scalar(
        select(Assignment).options(raiseload('*')).where(Assignment.id == assignment_id).with_for_update()
    )
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Выдача не найдена', NO_STORE)
    if assignment.guest_name_policy or not service.assignment_is_open(assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Личные QR-коды доступны для открытых именных выдач', NO_STORE)

    rows = await db.execute(
        select(Attempt, Person)
        .join(Person, Person.id == Attempt.person_id)
        .options(raiseload('*'))
        .where(Attempt.assignment_id == assignment_id, Attempt.status != STATUS_SUBMITTED, Person.is_active.is_(True))
        .order_by(Attempt.id)
        .with_for_update(of=Attempt)
    )
    now = now_utc()
    new_expiry = _access_until(assignment, CODE_AGE)
    active_sessions = 0
    unavailable_codes = 0
    issued_count = 0
    codes: list[PrintCode] = []
    for attempt, person in rows:
        expires_at = attempt.personal_access_until
        if expires_at and expires_at > now and (attempt.personal_session_hash or attempt.personal_code_hash):
            if attempt.personal_session_hash:
                active_sessions += 1
                continue
            code = _derive_code(attempt.id, attempt.personal_code_seed) if attempt.personal_code_seed else ''
            if not _valid(code, attempt.personal_code_hash):
                # Код старого формата или с прежним ключом продолжает открывать попытку.
                unavailable_codes += 1
                continue
            if assignment.closes_at:
                expires_at = min(expires_at, assignment.closes_at)
        else:
            expires_at = new_expiry
            code = _issue_code(attempt, expires_at)
            issued_count += 1
        codes.append(PrintCode(attempt_id=attempt.id, full_name=person.full_name, code=code, expires_at=expires_at))
    codes.sort(key=lambda code: code.full_name.casefold())
    if codes:
        record(
            db,
            'assignment.personal_access.print',
            'assignment',
            assignment_id,
            user.id,
            issued_count=issued_count,
            reused_count=len(codes) - issued_count,
        )
        await db.commit()
    response.headers.update(NO_STORE)
    return PrintCodesOut(
        codes=codes,
        expires_at=min((code.expires_at for code in codes), default=new_expiry),
        active_sessions=active_sessions,
        unavailable_codes=unavailable_codes,
    )


@management_router.delete('/attempts/{attempt_id}/personal-access', status_code=204, summary='Отозвать личный QR-код')
async def revoke(attempt_id: int, db: Db, user: PsychologistUser) -> Response:
    attempt = await service.find_attempt(db, attempt_id, lock=True)
    if attempt is None or attempt.person_id is None:
        raise _unavailable()
    attempt.personal_code_hash = attempt.personal_code_seed = None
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
    attempt.personal_code_hash = attempt.personal_code_seed = None
    attempt.personal_session_hash = hash_secret(session_key)
    attempt.personal_access_until = _access_until(attempt.assignment, SESSION_AGE)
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
