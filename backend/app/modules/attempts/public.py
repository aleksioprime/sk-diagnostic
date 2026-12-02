"""Прохождение по ссылке с отдельной гостевой попыткой в каждом браузере."""

import hashlib
import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status
from sk_common.deps import Db
from sqlalchemy import select

from app.core.config import settings
from app.modules.attempts import service
from app.modules.attempts.models import STATUS_ASSIGNED, Assignment, Attempt
from app.modules.attempts.router import attempt_out, question_out
from app.modules.attempts.schemas import AnswerIn, AnswerOut, GuestAttemptOut, GuestStartIn, TestOut

router = APIRouter(prefix='/v1/public/assignments', tags=['public attempts'])
COOKIE = 'skd_guest'
COOKIE_AGE = 30 * 24 * 60 * 60
TOKEN_PATTERN = re.compile(r'[A-Za-z0-9_-]{43}')


async def public_assignment(token: Annotated[str, Path(max_length=64)], db: Db, response: Response) -> Assignment:
    response.headers['Cache-Control'] = 'no-store'
    assignment = await db.scalar(
        select(Assignment).where(Assignment.public_token == token, Assignment.guest_name_policy.is_not(None))
    )
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Диагностика не найдена')
    return assignment


PublicAssignment = Annotated[Assignment, Depends(public_assignment)]


def _cookie(request: Request) -> str | None:
    key = request.cookies.get(COOKIE, '')
    return key if TOKEN_PATTERN.fullmatch(key) else None


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode('ascii')).hexdigest()


async def _attempt(db: Db, assignment: Assignment, key: str, *, lock: bool = False) -> Attempt | None:
    query = select(Attempt).where(Attempt.assignment_id == assignment.id, Attempt.guest_key_hash == _key_hash(key))
    if lock:
        query = query.with_for_update(of=Attempt).execution_options(populate_existing=True)
    return await db.scalar(query)


async def public_attempt(assignment: PublicAssignment, request: Request, db: Db) -> Attempt:
    key = _cookie(request)
    attempt = await _attempt(db, assignment, key, lock=True) if key else None
    if attempt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Попытка не найдена в этом браузере')
    return attempt


PublicAttempt = Annotated[Attempt, Depends(public_attempt)]


def _needs_gender(assignment: Assignment) -> bool:
    return assignment.test.code == 'motivation_learning'


def _out(assignment: Assignment, attempt: Attempt | None) -> GuestAttemptOut:
    test = assignment.test
    data = (
        attempt_out(attempt).model_dump()
        if attempt
        else {
            'id': None,
            'status': STATUS_ASSIGNED,
            'assignment_title': assignment.title,
            'test': TestOut.model_validate(test),
            'started_at': None,
            'submitted_at': None,
            'is_open': service.assignment_is_open(assignment),
            'needs_birth_date': service.needs_birth_date(test),
            'questions': [question_out(q) for q in test.questions if q.is_active],
            'answers': [],
        }
    )
    return GuestAttemptOut(
        **data, guest_name_policy=assignment.guest_name_policy, needs_gender=_needs_gender(assignment)
    )


@router.get('/{token}', response_model=GuestAttemptOut, summary='Открыть диагностику по ссылке')
async def get_guest_attempt(
    assignment: PublicAssignment, request: Request, response: Response, db: Db
) -> GuestAttemptOut:
    key = _cookie(request)
    attempt = await _attempt(db, assignment, key) if key else None
    if attempt is None and not service.assignment_is_open(assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Диагностика закрыта')
    if key is None:
        response.set_cookie(
            COOKIE,
            secrets.token_urlsafe(32),
            max_age=COOKIE_AGE,
            httponly=True,
            secure=settings.cookie_secure,
            samesite='lax',
            path=f'/api/v1/public/assignments/{assignment.public_token}',
        )
    return _out(assignment, attempt)


@router.post('/{token}/start', response_model=GuestAttemptOut, summary='Начать или продолжить гостевую попытку')
async def start_guest_attempt(
    assignment: PublicAssignment, payload: GuestStartIn, request: Request, db: Db
) -> GuestAttemptOut:
    key = _cookie(request)
    if key is None:
        raise HTTPException(status.HTTP_409_CONFLICT, 'Обновите страницу и разрешите cookie, чтобы начать диагностику')
    # Повторный запуск в одном браузере должен открыть ту же попытку.
    await db.refresh(assignment, ['is_active', 'closes_at'], with_for_update={'key_share': True})
    if not service.assignment_is_open(assignment):
        raise HTTPException(status.HTTP_409_CONFLICT, 'Диагностика закрыта')
    attempt = await _attempt(db, assignment, key)
    if attempt is None:
        name = ' '.join(payload.full_name.split()) if assignment.guest_name_policy != 'hidden' else ''
        if assignment.guest_name_policy == 'required' and not name:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Укажите ФИО')
        if _needs_gender(assignment) and not payload.gender:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Укажите пол: он нужен для расчёта результата')
        attempt = Attempt(
            assignment=assignment,
            status=STATUS_ASSIGNED,
            guest_key_hash=_key_hash(key),
            guest_name=name or None,
            guest_gender=payload.gender if _needs_gender(assignment) else None,
        )
        db.add(attempt)
    await service.start(db, attempt, payload.birth_date)
    await db.commit()
    await db.refresh(attempt, ['answers'])
    return _out(assignment, attempt)


@router.put('/{token}/answers/{question_id}', response_model=AnswerOut, summary='Сохранить ответ гостя')
async def save_guest_answer(attempt: PublicAttempt, question_id: int, payload: AnswerIn, db: Db) -> AnswerOut:
    answer = await service.save_answer(db, attempt, question_id, payload)
    await db.commit()
    await db.refresh(answer, ['ranking'])
    return AnswerOut.model_validate(answer)


@router.post('/{token}/submit', status_code=204, summary='Завершить гостевую попытку')
async def submit_guest_attempt(attempt: PublicAttempt, db: Db) -> Response:
    await service.submit(db, attempt)
    await db.commit()
    return Response(status_code=204, headers={'Cache-Control': 'no-store'})
