from fastapi import HTTPException, status
from sk_common.people.models import User
from sqlalchemy import or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.attempts.models import Assignment, AssignmentEditor, Attempt


def can_manage_editors(assignment: Assignment, user: User) -> bool:
    return user.is_superuser or assignment.created_by_id == user.id


def visible_assignments(user: User):
    if user.is_superuser:
        return true()
    editor = select(AssignmentEditor.user_id).where(
        AssignmentEditor.assignment_id == Assignment.id, AssignmentEditor.user_id == user.id
    )
    return or_(Assignment.editors_only.is_(False), Assignment.created_by_id == user.id, editor.exists())


async def _lock_visible_assignment(db: AsyncSession, user: User, assignment_id: int) -> bool:
    # У настроек доступа и других правок один порядок блокировок: выдача, затем попытка.
    locked_id = await db.scalar(
        select(Assignment.id)
        .where(Assignment.id == assignment_id, visible_assignments(user))
        .with_for_update(of=Assignment)
    )
    return locked_id is not None


async def get_assignment(db: AsyncSession, user: User, assignment_id: int, *, lock: bool = False) -> Assignment:
    if lock and not await _lock_visible_assignment(db, user, assignment_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Выдача не найдена')
    # Проверяем доступ отдельным запросом: пока ожидали блокировку, редактора могли убрать.
    assignment = await db.scalar(select(Assignment).where(Assignment.id == assignment_id, visible_assignments(user)))
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Выдача не найдена')
    return assignment


async def find_staff_attempt(db: AsyncSession, user: User, attempt_id: int, *, lock: bool = False) -> Attempt | None:
    if lock:
        assignment_id = await db.scalar(select(Attempt.assignment_id).where(Attempt.id == attempt_id))
        if assignment_id is None or not await _lock_visible_assignment(db, user, assignment_id):
            return None
    query = (
        select(Attempt)
        .join(Assignment, Assignment.id == Attempt.assignment_id)
        .where(Attempt.id == attempt_id, visible_assignments(user))
    )
    if lock:
        query = query.with_for_update(of=Attempt).execution_options(populate_existing=True)
    return await db.scalar(query)
