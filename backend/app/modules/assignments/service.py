"""Выдачи методик и результаты — для психологов."""

import json
import secrets
from collections import Counter
from collections.abc import Iterable
from io import BytesIO
from uuid import UUID

from fastapi import HTTPException, status
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from sk_common.people.models import PERSON_SOURCE_SKOLSTREAM, Person, StudyClass, User
from sk_common.people.service import apply_directory
from sk_common.skolstream import SkolstreamClient, SkolstreamError
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assignments.participants import register_people
from app.modules.assignments.schemas import AssignmentIn, NamedParticipantsIn
from app.modules.attempts.models import Assignment, Attempt
from app.modules.attempts.service import has_scoring
from app.modules.tests.models import Test


def not_found(message: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, message)


async def class_student_ids(db: AsyncSession, class_id: int, roster: list[UUID] | None = None) -> list[int]:
    query = select(Person.id).where(
        Person.class_id == class_id, Person.is_active.is_(True), Person.is_student.is_(True)
    )
    if roster is not None:
        query = query.where(or_(Person.source != PERSON_SOURCE_SKOLSTREAM, Person.skolstream_id.in_(roster)))
    return list(await db.scalars(query))


async def _new_token(db: AsyncSession) -> str:
    while True:
        token = secrets.token_urlsafe(32)
        if not await db.scalar(select(Assignment.id).where(Assignment.public_token == token)):
            return token


async def create_assignment(db: AsyncSession, user: User, payload: AssignmentIn) -> Assignment:
    test = await db.get(Test, payload.test_id)
    if test is None or not test.is_active:
        raise not_found('Методика не найдена')
    if not has_scoring(test):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'У методики нет расчёта: результаты учеников не посчитаются')
    study_class = None
    default_title = test.title
    if payload.class_id is not None:
        study_class = await db.get(StudyClass, payload.class_id)
        if study_class is None or not study_class.is_active:
            raise not_found('Класс не найден')
        participants = await class_student_ids(db, study_class.id)
        default_title = f'{test.title} - {study_class.name}'
    else:
        participants = await named_participant_ids(db, user, payload)
    assignment = Assignment(
        test=test,
        study_class=study_class,
        title=payload.title.strip() or default_title[:500],
        public_token=await _new_token(db),
        guest_name_policy=payload.guest_name_policy,
        created_by_id=user.id,
        editors_only=True,
    )
    db.add(assignment)
    await db.flush()
    await add_students(db, assignment, participants)
    return assignment


async def check_participants(db: AsyncSession, person_ids: list[int]) -> None:
    found = set(await db.scalars(select(Person.id).where(Person.id.in_(person_ids), Person.is_active.is_(True))))
    if found != set(person_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Участник не найден или отключён')


async def named_participant_ids(db: AsyncSession, user: User, payload: NamedParticipantsIn) -> list[int]:
    ids = payload.person_ids + await register_people(db, payload.new_participants, user.id)
    if ids:
        await check_participants(db, ids)
    return ids


async def add_students(db: AsyncSession, assignment: Assignment, person_ids: list[int]) -> int:
    """Попытки для учеников, которых ещё нет в выдаче. Возвращает, сколько добавлено."""
    if not person_ids:
        return 0
    rows = await db.scalars(
        insert(Attempt)
        .values([{'assignment_id': assignment.id, 'person_id': person_id} for person_id in sorted(set(person_ids))])
        .on_conflict_do_nothing(index_elements=[Attempt.assignment_id, Attempt.person_id])
        .returning(Attempt.id)
    )
    return len(rows.all())


async def sync_class(
    db: AsyncSession, assignment: Assignment, study_class: StudyClass, skolstream: SkolstreamClient
) -> int:
    roster = None
    if study_class.skolstream_id:
        try:
            directory = await skolstream.fetch_directory()
            classes, users = directory['classes'], directory['users']
            if not isinstance(classes, list) or not isinstance(users, list):
                raise ValueError('Некорректный формат справочника')
        except (SkolstreamError, KeyError, TypeError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY, 'Не удалось получить состав класса из SkolStream. Попробуйте ещё раз.'
            ) from exc

        external_id = str(study_class.skolstream_id)
        if not any(str(item['id']) == external_id for item in classes):
            raise HTTPException(status.HTTP_409_CONFLICT, 'Класс не найден в справочнике SkolStream')
        # Первый класс в выгрузке считается текущим, следующие относятся к предыдущим годам.
        students = [
            item
            for item in users
            if item.get('is_student')
            and item.get('is_active', True)
            and str((item.get('class_ids') or [None])[0]) == external_id
        ]
        roster = [UUID(str(item['id'])) for item in students]
        # Запросы для разных выдач одного класса могут обновлять одних и тех же людей.
        await db.scalar(select(StudyClass.id).where(StudyClass.id == study_class.id).with_for_update(key_share=True))
        await apply_directory(db, {'users': students}, full=False)

    return await add_students(db, assignment, await class_student_ids(db, study_class.id, roster))


async def status_counts(db: AsyncSession, assignment_ids: list[int]) -> dict[int, Counter]:
    counts: dict[int, Counter] = {i: Counter() for i in assignment_ids}
    if assignment_ids:
        rows = await db.execute(
            select(Attempt.assignment_id, Attempt.status, func.count())
            .where(Attempt.assignment_id.in_(assignment_ids))
            .group_by(Attempt.assignment_id, Attempt.status)
        )
        for assignment_id, state, count in rows.all():
            counts[assignment_id][state] = count
    return counts


async def assignment_attempts(db: AsyncSession, assignment_id: int) -> list[Attempt]:
    rows = await db.scalars(
        select(Attempt)
        .outerjoin(Person, Person.id == Attempt.person_id)
        .where(Attempt.assignment_id == assignment_id)
        .order_by(func.coalesce(Person.last_name, Attempt.guest_name), Person.first_name, Attempt.id)
    )
    return list(rows.unique())


# --- Краткий итог для таблиц и выгрузки -----------------------------------------------------

DOMIKI_SUMMARY_COLUMNS = (
    'Вегетативный коэффициент',
    'Эмоциональный фон',
    'Самооценка',
    'Отношение к школе',
    'Обратить внимание',
)
DEFAULT_SUMMARY_COLUMNS = {
    'motivation_learning': (
        'Уровень',
        'Сумма баллов',
        'Интерпретация',
        'Познавательная активность',
        'Мотивация достижения',
        'Тревожность',
        'Гнев',
    ),
    'domiki_emotion_primary': DOMIKI_SUMMARY_COLUMNS,
    'domiki_emotion_middle': DOMIKI_SUMMARY_COLUMNS,
}


def summary_columns(test_code: str, result_keys: Iterable[str]) -> list[str]:
    return list(dict.fromkeys((*DEFAULT_SUMMARY_COLUMNS.get(test_code, ()), *result_keys)))


def summary(data: dict | None) -> dict[str, str]:
    """Главные показатели результата одной строкой на ученика. Формат зависит от методики."""
    if not data:
        return {}
    if isinstance(data.get('summary'), dict):  # скрипт расчёта сам задаёт колонки
        return {str(key): _cell(value) for key, value in data['summary'].items()}
    result = data.get('result') or {}
    if 'level' in result:  # мотивация учения
        items = {
            'Уровень': f'{result["level"]} — {result.get("level_description", "")}',
            'Сумма баллов': result.get('total_score'),
            'Интерпретация': result.get('interpretation'),
        }
        for scale in data.get('scales') or []:
            items[scale['title']] = f'{scale["value"]} ({scale["level_label"]})'
        return items
    if 'vegetative_coefficient' not in result:
        return {}
    items = {
        'Вегетативный коэффициент': _value_label(result.get('vegetative_coefficient')),
        'Эмоциональный фон': _value_label(result.get('emotional_background'), 'title'),
        'Самооценка': (result.get('self_esteem') or {}).get('label'),
        'Отношение к школе': (result.get('school_relation') or {}).get('label'),
    }
    attention = [d['title'] for d in data.get('domains') or [] if d.get('status') == 'attention']
    items['Обратить внимание'] = ', '.join(attention) or 'нет'
    return items


def _cell(value):
    """В ячейку таблицы — только простое значение."""
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return json.dumps(value, ensure_ascii=False)


def _value_label(item: dict | None, key: str = 'label') -> str | None:
    if not item:
        return None
    return f'{item.get("value")} — {item.get(key)}'


STATUS_TITLES = {'assigned': 'Не начата', 'in_progress': 'Начата', 'submitted': 'Завершена'}


def export_xlsx(assignment: Assignment, attempts: list[Attempt]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = 'Результаты'
    summaries = [summary(a.result.data if a.result else None) for a in attempts]
    keys = list(dict.fromkeys(key for item in summaries for key in item))
    participant = 'Ученик' if assignment.class_id else 'Участник'
    header = ['№', participant, 'Класс', 'Дата рождения', 'Статус', 'Завершена', *keys, 'Ошибка расчёта']
    sheet.append(header)
    for number, (attempt, items) in enumerate(zip(attempts, summaries, strict=True), 1):
        person = attempt.person
        sheet.append(
            [
                number,
                attempt.participant_name,
                person.study_class.name if person and person.study_class else '',
                attempt.birth_date,
                STATUS_TITLES.get(attempt.status, attempt.status),
                attempt.submitted_at.astimezone().replace(tzinfo=None) if attempt.submitted_at else None,
                *[items.get(key) for key in keys],
                attempt.result.error if attempt.result and attempt.result.error else None,
            ]
        )
    for row in sheet.iter_rows():
        for cell in row:
            if cell.data_type == 'f':
                cell.data_type = 's'
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical='top')
    widths = [5, 32, 8, 14, 12, 18] + [28] * len(keys) + [30]
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = 'C2'
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
