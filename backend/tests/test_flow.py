"""Выдача классу, прохождение учеником, расчёт, результаты и права."""

from asyncio import gather
from io import BytesIO
from uuid import UUID

import pytest
from openpyxl import load_workbook
from sk_common.people.models import PERSON_SOURCE_SKOLSTREAM, Person
from sk_common.skolstream import SkolstreamError
from sk_common.testing import CLASS_ID, STUDENT_ID, login_as
from sqlalchemy import select

from app.modules.attempts.models import Assignment
from tests.conftest import other_client
from tests.helpers import login_psychologist, login_student, motivation_test, ranking_test, school_class

pytestmark = pytest.mark.usefixtures('redis_clean')


async def _assign(db, client, test, study_class) -> dict:
    response = await client.post('/api/v1/assignments', json={'test_id': test.id, 'class_id': study_class.id})
    assert response.status_code == 201, response.text
    return response.json()


async def test_psychologist_assigns_class(db, client):
    await login_psychologist(db, client)
    test = await motivation_test(db)
    study_class, _ = await school_class(db)

    classes = (await client.get('/api/v1/classes')).json()
    assert [(c['name'], c['students_count']) for c in classes] == [('7В', 3)]
    tests = (await client.get('/api/v1/tests')).json()
    assert tests[0]['needs_birth_date'] is True and tests[0]['questions_count'] == 40

    assignment = await _assign(db, client, test, study_class)
    assert assignment['title'] == 'Диагностика мотивации учения - 7В'
    assert assignment['total'] == 3 and assignment['assigned'] == 3
    assert [a['student']['full_name'] for a in assignment['attempts']][0] == 'Ученик1 Тест'


async def test_student_can_save_birth_date_in_own_profile(db, client):
    profile_url = '/api/v1/auth/me/birth-date'
    assert (await client.get(profile_url)).status_code == 401
    await login_psychologist(db, client)
    test = await motivation_test(db)
    study_class, students = await school_class(db, students=1)
    students[0].source = PERSON_SOURCE_SKOLSTREAM
    students[0].skolstream_id = UUID(STUDENT_ID)
    await db.commit()
    assignment = await _assign(db, client, test, study_class)
    attempt_id = assignment['attempts'][0]['id']

    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        before = await pupil.get(profile_url)
        assert before.json() == {'birth_date': None}
        assert before.headers['cache-control'] == 'no-store'
        assert (await pupil.put(profile_url, json={'birth_date': '2999-01-01'})).status_code == 400
        payload = {'birth_date': '2013-03-10'}
        saved = await pupil.put(profile_url, json=payload)
        assert saved.status_code == 200 and saved.json() == payload
        assert (await pupil.get(profile_url)).json() == payload
        mine = (await pupil.get('/api/v1/my/attempts')).json()
        assert mine[0]['needs_birth_date'] is False
        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})).status_code == 200

    assert (await client.get(profile_url)).json() == {'birth_date': None}


async def test_psychologist_can_set_birth_date_from_assignment(db, client):
    await login_psychologist(db, client)
    test = await motivation_test(db)
    school, students = await school_class(db, students=1)
    assignment = await _assign(db, client, test, school)
    attempt_id = assignment['attempts'][0]['id']
    path = f'/api/v1/attempts/{attempt_id}/birth-date'
    payload = {'birth_date': '2013-04-15'}

    async with other_client(client) as pupil:
        assert (await pupil.put(path, json=payload)).status_code == 401
        await login_student(db, pupil, students[0])
        assert (await pupil.put(path, json=payload)).status_code == 403
        assert (await client.put(path, json={'birth_date': '2999-01-01'})).status_code == 400
        saved = await client.put(path, json=payload)
        assert saved.status_code == 200 and saved.json()['birth_date'] == payload['birth_date']
        refreshed = (await client.get(f'/api/v1/assignments/{assignment["id"]}')).json()
        assert refreshed['attempts'][0]['student']['birth_date'] == payload['birth_date']
        assert (await pupil.get('/api/v1/auth/me/birth-date')).json() == payload
        started = await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})
        assert started.status_code == 200


async def test_student_passes_motivation(db, client):
    await login_psychologist(db, client)
    test = await motivation_test(db)
    study_class, students = await school_class(db)
    assignment = await _assign(db, client, test, study_class)
    columns = [
        'Уровень',
        'Сумма баллов',
        'Интерпретация',
        'Познавательная активность',
        'Мотивация достижения',
        'Тревожность',
        'Гнев',
    ]
    assert assignment['summary_columns'] == columns
    assert all(not attempt['summary'] for attempt in assignment['attempts'])

    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        mine = (await pupil.get('/api/v1/my/attempts')).json()
        assert len(mine) == 1 and mine[0]['needs_birth_date'] is True
        attempt_id = mine[0]['id']

        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})).status_code == 400
        started = await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={'birth_date': '2013-03-10'})
        assert started.status_code == 200 and started.json()['status'] == 'in_progress'
        questions = started.json()['questions']
        assert len(questions) == 40 and len(questions[0]['scale_options']) == 4

        # Не на все вопросы — отправить нельзя
        first = questions[0]
        answer = {'scale_option_id': first['scale_options'][1]['id']}
        assert (
            await pupil.put(f'/api/v1/my/attempts/{attempt_id}/answers/{first["id"]}', json=answer)
        ).status_code == 200
        incomplete = await pupil.post(f'/api/v1/my/attempts/{attempt_id}/submit')
        assert incomplete.status_code == 400 and len(incomplete.json()['detail']['question_ids']) == 39

        wrong = await pupil.put(f'/api/v1/my/attempts/{attempt_id}/answers/{first["id"]}', json={'scale_option_id': 1})
        assert wrong.status_code == 400

        for question in questions:
            option = question['scale_options'][(question['order'] % 4)]
            await pupil.put(
                f'/api/v1/my/attempts/{attempt_id}/answers/{question["id"]}', json={'scale_option_id': option['id']}
            )
        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/submit')).status_code == 204
        done = (await pupil.get('/api/v1/my/attempts')).json()[0]
        assert done['status'] == 'submitted' and done['is_open'] is False
        # Ученик не видит результат и не может ничего поменять
        again = await pupil.put(f'/api/v1/my/attempts/{attempt_id}/answers/{first["id"]}', json=answer)
        assert again.status_code == 409
        assert (await pupil.get(f'/api/v1/attempts/{attempt_id}')).status_code == 403

    detail = (await client.get(f'/api/v1/attempts/{attempt_id}')).json()
    assert detail['result_status'] == 'calculated'
    assert detail['result']['student']['age'] == 13
    assert {s['code'] for s in detail['result']['scales']} == {
        'cognitive_activity',
        'achievement_motivation',
        'anxiety',
        'anger',
    }
    assert detail['summary']['Уровень'].startswith(detail['result']['result']['level'])
    assert detail['answers'][0]['answer'] in ('Почти никогда', 'Иногда', 'Часто', 'Почти всегда')

    overview = (await client.get(f'/api/v1/assignments/{assignment["id"]}')).json()
    assert overview['submitted'] == 1 and overview['assigned'] == 2
    assert overview['summary_columns'] == columns
    assert list(detail['summary']) == columns

    export = await client.get(f'/api/v1/assignments/{assignment["id"]}/export.xlsx')
    rows = list(load_workbook(BytesIO(export.content))['Результаты'].values)
    assert rows[0][:3] == ('№', 'Ученик', 'Класс') and 'Уровень' in rows[0]
    assert rows[1][4] == 'Завершена'


async def test_ranking_must_be_complete(db, client):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, students = await school_class(db, students=1)
    await _assign(db, client, test, study_class)
    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        attempt_id = (await pupil.get('/api/v1/my/attempts')).json()[0]['id']
        started = (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})).json()
        question = started['questions'][0]
        ids = [o['id'] for o in question['options']]
        url = f'/api/v1/my/attempts/{attempt_id}/answers/{question["id"]}'
        assert (await pupil.put(url, json={'ranking': [ids[0], ids[0]]})).status_code == 400
        assert (await pupil.put(url, json={'ranking': ids[:2]})).json()['ranking_ids'] == ids[:2]
        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/submit')).status_code == 400
        await pupil.put(url, json={'ranking': list(reversed(ids))})
        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/submit')).status_code == 204

    detail = (await client.get(f'/api/v1/attempts/{attempt_id}')).json()
    assert detail['result_status'] == 'calculated' and detail['result'] == {'total': 1}


async def test_new_students_and_removal(db, client):
    await login_psychologist(db, client)
    test = await motivation_test(db)
    study_class, students = await school_class(db, students=2)
    assignment = await _assign(db, client, test, study_class)

    db.add(Person(last_name='Новенький', first_name='Тест', is_student=True, class_id=study_class.id))
    await db.commit()
    synced = (await client.post(f'/api/v1/assignments/{assignment["id"]}/sync')).json()
    assert synced['total'] == 3

    newcomer = next(a for a in synced['attempts'] if a['student']['full_name'] == 'Новенький Тест')
    assert (await client.delete(f'/api/v1/attempts/{newcomer["id"]}')).status_code == 204

    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        attempt_id = (await pupil.get('/api/v1/my/attempts')).json()[0]['id']
        await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={'birth_date': '2013-01-01'})
    assert (await client.delete(f'/api/v1/attempts/{attempt_id}')).status_code == 204

    closed = (await client.patch(f'/api/v1/assignments/{assignment["id"]}', json={'is_active': False})).json()
    assert closed['is_active'] is False
    async with other_client(client) as pupil:
        await login_student(db, pupil, students[1])
        assert (await pupil.get('/api/v1/my/attempts')).json() == []


async def test_sync_class_fetches_new_student_from_skolstream(db, client, skolstream):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, students = await school_class(db, students=1)
    study_class.skolstream_id = UUID(CLASS_ID)
    await db.commit()
    assignment = await _assign(db, client, test, study_class)
    attempt_id = assignment['attempts'][0]['id']
    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        assert (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})).status_code == 200

    gone_id = '4f6b2c1e-0000-4000-8000-000000000003'
    db.add(
        Person(skolstream_id=UUID(gone_id), source=PERSON_SOURCE_SKOLSTREAM, is_student=True, class_id=study_class.id)
    )
    await db.commit()
    skolstream.directory['users'].append(
        {'id': gone_id, 'is_student': True, 'class_ids': ['7a1d0c55-0000-4000-8000-000000000011', CLASS_ID]}
    )

    url = f'/api/v1/assignments/{assignment["id"]}/sync'
    responses = await gather(client.post(url), client.post(url))
    assert all(response.status_code == 200 for response in responses), [response.text for response in responses]
    reused, result = sorted((response.json() for response in responses), key=lambda response: response['added'])
    assert reused['added'] == 0 and result['added'] == 1
    assert result['total'] == 2 and result['in_progress'] == 1
    assert next(a for a in result['attempts'] if a['id'] == attempt_id)['status'] == 'in_progress'
    assert skolstream.requested_since == [None, None]

    newcomer = await db.scalar(select(Person).where(Person.skolstream_id == UUID(STUDENT_ID)))
    assert newcomer.class_id == study_class.id
    async with other_client(client) as pupil:
        await login_student(db, pupil, newcomer)
        mine = (await pupil.get('/api/v1/my/attempts')).json()
        assert [attempt['id'] for attempt in mine] == [a['id'] for a in result['attempts'] if a['id'] != attempt_id]


async def test_unlinked_assignment_accepts_participants_without_linking_class(db, client):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, students = await school_class(db, students=1)
    assignment = Assignment(test_id=test.id, title='Перенесённая выдача')
    db.add(assignment)
    await db.commit()
    url = f'/api/v1/assignments/{assignment.id}'

    assert (await client.post(f'{url}/sync', json={'class_id': study_class.id})).status_code == 409
    updated = await client.post(f'{url}/students', json={'person_ids': [students[0].id]})
    assert updated.status_code == 200, updated.text
    assert updated.json()['class_id'] is None
    assert updated.json()['total'] == 1


async def test_class_sync_preserves_attempts_if_skolstream_is_unavailable(db, client, skolstream, monkeypatch):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, _ = await school_class(db, students=1)
    study_class.skolstream_id = UUID(CLASS_ID)
    await db.commit()
    assignment = await _assign(db, client, test, study_class)
    url = f'/api/v1/assignments/{assignment["id"]}'

    async def unavailable():
        raise SkolstreamError('SkolStream недоступен')

    monkeypatch.setattr(skolstream, 'fetch_directory', unavailable)
    assert (await client.post(f'{url}/sync')).status_code == 502
    assert (await client.get(url)).json()['attempts'] == assignment['attempts']


async def test_named_assignment_searches_full_name_and_issues_only_to_selected_people(db, client):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, others = await school_class(db, students=1)
    person = Person(last_name='Орлова', first_name='Анна', middle_name='Ивановна', email='candidate@example.org')
    db.add(person)
    await db.commit()

    matches = await client.get('/api/v1/participants', params={'q': 'Орлова Анна Ивановна'})
    assert matches.status_code == 200, matches.text
    assert [item['person_id'] for item in matches.json()] == [person.id]
    payload = {'test_id': test.id, 'person_ids': [person.id]}
    response = await client.post('/api/v1/assignments', json=payload)
    assert response.status_code == 201, response.text
    assert response.json()['class_id'] is None
    assert response.json()['public_token'] is None
    assert [item['student']['person_id'] for item in response.json()['attempts']] == [person.id]
    mixed = await client.post('/api/v1/assignments', json={**payload, 'class_id': study_class.id})
    assert mixed.status_code == 422
    async with other_client(client) as participant:
        await login_student(db, participant, person)
        assert len((await participant.get('/api/v1/my/attempts')).json()) == 1
    async with other_client(client) as other:
        await login_student(db, other, others[0])
        assert (await other.get('/api/v1/my/attempts')).json() == []


async def test_participant_list_filters_class_and_excludes_enrolled_before_pagination(db, client):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, students = await school_class(db, students=4)
    students[3].is_active = False
    db.add(Person(last_name='Ученик0', first_name='Тест', class_id=study_class.id, is_employee=True))
    await db.commit()
    response = await client.post('/api/v1/assignments', json={'test_id': test.id, 'person_ids': [students[0].id]})
    assert response.status_code == 201, response.text

    url = '/api/v1/participants'
    params = {'class_id': study_class.id, 'assignment_id': response.json()['id'], 'limit': 1}
    for offset, student in enumerate(students[1:3]):
        page = await client.get(url, params={**params, 'offset': offset})
        assert page.status_code == 200, page.text
        assert [row['person_id'] for row in page.json()] == [student.id]
    assert (await client.get(url, params={**params, 'offset': 2})).json() == []
    search = await client.get(url, params={**params, 'q': 'Ученик3 Тест'})
    assert [row['person_id'] for row in search.json()] == [students[2].id]


async def test_access_rules(db, client):
    await login_as(db, client, email='teacher@example.org')
    assert (await client.get('/api/v1/assignments')).status_code == 403
    assert (await client.get('/api/v1/auth/me')).json()['is_psychologist'] is False
    assert (await client.get('/api/v1/psychologists')).status_code == 403

    async with other_client(client) as admin_client:
        await login_as(db, admin_client, email='admin@example.org', is_superuser=True)
        teacher = await admin_client.get('/api/v1/directory/employees', params={'q': 'teacher'})
        assert teacher.status_code == 200
        from sk_common.people.models import User
        from sqlalchemy import select

        person_id = await db.scalar(select(User.person_id).where(User.email == 'teacher@example.org'))
        staff = await admin_client.put('/api/v1/psychologists', json={'person_ids': [person_id]})
        assert [p['email'] for p in staff.json()] == ['teacher@example.org']

    assert (await client.get('/api/v1/assignments')).status_code == 200
    assert (await client.get('/api/v1/auth/me')).json()['is_psychologist'] is True


async def test_parallel_saves_do_not_duplicate(db, client):
    """Быстрые клики по цветам: несколько сохранений одного вопроса одновременно."""
    import asyncio

    await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, students = await school_class(db, students=1)
    await _assign(db, client, test, study_class)
    async with other_client(client) as pupil:
        await login_student(db, pupil, students[0])
        attempt_id = (await pupil.get('/api/v1/my/attempts')).json()[0]['id']
        question = (await pupil.post(f'/api/v1/my/attempts/{attempt_id}/start', json={})).json()['questions'][0]
        ids = [o['id'] for o in question['options']]
        url = f'/api/v1/my/attempts/{attempt_id}/answers/{question["id"]}'
        responses = await asyncio.gather(*[pupil.put(url, json={'ranking': ids[: n + 1]}) for n in range(3)])
        assert [r.status_code for r in responses] == [200, 200, 200]
        saved = (await pupil.get(f'/api/v1/my/attempts/{attempt_id}')).json()['answers']
        assert len(saved) == 1 and len(saved[0]['ranking_ids']) in (1, 2, 3)
