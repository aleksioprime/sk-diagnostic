from difflib import SequenceMatcher

from sk_common.audit import record
from sk_common.people.models import PERSON_SOURCE_LOCAL, Person
from sk_common.people.service import split_full_name
from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assignments.schemas import NewParticipantIn
from app.modules.attempts.models import ParticipantRegistration


def _normalized(value: str) -> str:
    return value.casefold().replace('ё', 'е')


def _similarity(word: str, candidate: str) -> float:
    if candidate.startswith(word):
        return 1.0
    return SequenceMatcher(None, word, candidate).ratio()


async def similar_people(db: AsyncSession, query: str) -> list[Person]:
    words = _normalized(query).split()
    if len(words) < 2:
        return []
    first, second = words[:2]
    middle = ' '.join(words[2:])
    names = func.replace(func.lower(func.concat_ws(' ', Person.last_name, Person.first_name)), 'ё', 'е')
    fragments = {part for word in (first, second) for part in (word[:3], word[-3:])}
    matches = [names.contains(part, autoescape=True) for part in sorted(fragments)]
    score = sum(case((match, 1), else_=0) for match in matches)
    candidates = (
        await db.execute(
            select(Person.id, Person.last_name, Person.first_name, Person.middle_name)
            .where(Person.is_active.is_(True), or_(*matches))
            .order_by(score.desc(), Person.id)
            .limit(250)
        )
    ).all()

    ranked = []
    for person_id, last_name, first_name, middle_name in candidates:
        last, given = _normalized(last_name), _normalized(first_name)
        points = (
            max(
                _similarity(first, last) + _similarity(second, given),
                _similarity(first, given) + _similarity(second, last),
            )
            / 2
        )
        if points >= 0.76:
            patronymic_score = _similarity(middle, _normalized(middle_name)) if middle else 0
            ranked.append((-points, -patronymic_score, last, given, person_id))
    ids = [row[-1] for row in sorted(ranked)[:8]]
    if not ids:
        return []
    people = {person.id: person for person in (await db.scalars(select(Person).where(Person.id.in_(ids)))).unique()}
    return [people[person_id] for person_id in ids if person_id in people]


async def register_people(db: AsyncSession, drafts: list[NewParticipantIn], actor_id: int) -> list[int]:
    ids = []
    for draft in sorted(drafts, key=lambda item: item.registration_id):
        prior = await db.get(ParticipantRegistration, draft.registration_id)
        if prior is not None:
            ids.append(prior.person_id)
            continue
        last_name, first_name, middle_name = split_full_name(draft.full_name)
        person = Person(source=PERSON_SOURCE_LOCAL, last_name=last_name, first_name=first_name, middle_name=middle_name)
        db.add(person)
        await db.flush()
        created_id = await db.scalar(
            insert(ParticipantRegistration)
            .values(id=draft.registration_id, person_id=person.id)
            .on_conflict_do_nothing()
            .returning(ParticipantRegistration.person_id)
        )
        if created_id is None:
            # Параллельное сохранение той же формы уже создало персону.
            await db.delete(person)
            prior = await db.get(ParticipantRegistration, draft.registration_id)
            ids.append(prior.person_id)
        else:
            record(db, 'participant.create', 'person', created_id, actor_id)
            ids.append(created_id)
    return ids
