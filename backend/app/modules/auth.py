"""Вход — из sk_common. В ответе /me — относится ли человек к психологической службе."""

from datetime import date

from fastapi import HTTPException, Request, Response, status
from sk_common.audit import record
from sk_common.auth.router import create_auth_router
from sk_common.auth.schemas import Me
from sk_common.deps import CurrentUser, Db
from sk_common.people.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assignments.schemas import BirthDateIn
from app.modules.staff.permissions import is_psychologist


class DiagnosticMe(Me):
    is_psychologist: bool = False


async def _me_extra(db: AsyncSession, request: Request, user: User) -> dict:
    return {'is_psychologist': await is_psychologist(db, user)}


router = create_auth_router(me_model=DiagnosticMe, me_extra=_me_extra)


@router.get('/me/birth-date', response_model=BirthDateIn, summary='Моя дата рождения')
async def my_birth_date(response: Response, user: CurrentUser) -> BirthDateIn:
    response.headers['Cache-Control'] = 'no-store'
    return BirthDateIn(birth_date=user.person.birth_date if user.person else None)


@router.put('/me/birth-date', response_model=BirthDateIn, summary='Сохранить мою дату рождения')
async def save_my_birth_date(payload: BirthDateIn, db: Db, user: CurrentUser) -> BirthDateIn:
    if user.person is None:
        raise HTTPException(status.HTTP_409_CONFLICT, 'К учётной записи не привязана карточка')
    if payload.birth_date and payload.birth_date > date.today():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Дата рождения не может быть в будущем')
    if user.person.birth_date != payload.birth_date:
        user.person.birth_date = payload.birth_date
        record(db, 'person.birth_date', 'person', user.person.id, user.id)
        await db.commit()
    return payload
