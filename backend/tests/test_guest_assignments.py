from asyncio import gather
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.modules.attempts.models import Assignment
from tests.conftest import other_client
from tests.helpers import login_psychologist, motivation_test, ranking_test, school_class


async def create_guest(client, test, policy):
    response = await client.post('/api/v1/assignments', json={'test_id': test.id, 'guest_name_policy': policy})
    assert response.status_code == 201, response.text
    assignment = response.json()
    return assignment, f'/api/v1/public/assignments/{assignment["public_token"]}'


async def test_public_link_keeps_each_browser_attempt_separate(db, client):
    await login_psychologist(db, client)
    test = await ranking_test(db)
    assignment, link = await create_guest(client, test, 'hidden')
    assert assignment['total'] == 0
    assert assignment['class_id'] is None
    admin_url = f'/api/v1/assignments/{assignment["id"]}'

    async with other_client(client) as first, other_client(client) as second:
        intro = await first.get(link)
        assert intro.status_code == 200, intro.text
        assert intro.headers['cache-control'] == 'no-store'
        assert 'HttpOnly' in intro.headers['set-cookie']
        assert intro.json()['id'] is None
        assert intro.json()['guest_name_policy'] == 'hidden'
        assert (await second.post(f'{link}/start', json={})).status_code == 409

        body = {'full_name': 'Имя не сохраняется'}
        starts = await gather(first.post(f'{link}/start', json=body), first.post(f'{link}/start', json=body))
        assert all(response.status_code == 200 for response in starts), [response.text for response in starts]
        attempt = starts[0].json()
        assert starts[1].json()['id'] == attempt['id']
        assert all(response.json()['status'] == 'in_progress' for response in starts)
        question = attempt['questions'][0]
        answer_path = f'{link}/answers/{question["id"]}'
        ranking = [option['id'] for option in question['options']]
        assert (await second.put(answer_path, json={'ranking': ranking})).status_code == 404
        assert (await first.put(answer_path, json={'ranking': ranking})).status_code == 200
        assert (await first.get(link)).json()['answers'][0]['ranking_ids'] == ranking
        assert (await first.post(f'{link}/submit')).status_code == 204
        completed = (await first.get(link)).json()
        assert completed['status'] == 'submitted' and completed['answers'] == [] and 'result' not in completed

        assert (await second.get(link)).json()['id'] is None
        second_attempt = await second.post(f'{link}/start', json={})
        assert second_attempt.status_code == 200, second_attempt.text
        assert second_attempt.json()['id'] != attempt['id']
        assert second_attempt.json()['status'] == 'in_progress'
        assert second_attempt.json()['answers'] == []
        assert (await first.get(f'/api/v1/attempts/{attempt["id"]}')).status_code == 401

        await client.patch(admin_url, json={'is_active': False})
        assert (await second.put(answer_path, json={'ranking': ranking})).status_code == 409

    attempts = (await client.get(admin_url)).json()['attempts']
    assert len(attempts) == 2
    assert all(row['student']['person_id'] is None and row['student']['full_name'] == 'Без имени' for row in attempts)
    result = (await client.get(f'/api/v1/attempts/{attempt["id"]}')).json()
    assert result['result'] == {'total': 1}

    school, _ = await school_class(db)
    private = await client.post('/api/v1/assignments', json={'test_id': test.id, 'class_id': school.id})
    private_token = await db.scalar(select(Assignment.public_token).where(Assignment.id == private.json()['id']))
    assert (await client.get(f'/api/v1/public/assignments/{private_token}')).status_code == 404


@pytest.mark.parametrize(('policy', 'name'), [('optional', ''), ('required', ' =1+1 ')])
async def test_guest_name_policy_and_excel(db, client, policy, name):
    await login_psychologist(db, client)
    assignment, link = await create_guest(client, await ranking_test(db), policy)
    async with other_client(client) as guest:
        assert (await guest.get(link)).status_code == 200
        if policy == 'required':
            assert (await guest.post(f'{link}/start', json={'full_name': ' '})).status_code == 400
        started = await guest.post(f'{link}/start', json={'full_name': name})
        assert started.status_code == 200, started.text
    excel = await client.get(f'/api/v1/assignments/{assignment["id"]}/export.xlsx')
    assert excel.status_code == 200
    cell = load_workbook(BytesIO(excel.content)).active['B2']
    assert cell.value == (name.strip() or 'Без имени')
    assert cell.data_type == 's'


async def test_guest_motivation_collects_the_data_required_for_scoring(db, client):
    await login_psychologist(db, client)
    assignment, link = await create_guest(client, await motivation_test(db), 'hidden')
    async with other_client(client) as guest:
        intro = (await guest.get(link)).json()
        assert intro['needs_birth_date'] and intro['needs_gender']
        assert (await guest.post(f'{link}/start', json={'birth_date': '2013-01-15'})).status_code == 400
        assert (await guest.post(f'{link}/start', json={'gender': 'female'})).status_code == 400
        started = await guest.post(f'{link}/start', json={'birth_date': '2013-01-15', 'gender': 'female'})
        assert started.status_code == 200, started.text
        birth_date_path = f'/api/v1/attempts/{started.json()["id"]}/birth-date'
        changed = await client.put(birth_date_path, json={'birth_date': '2013-02-15'})
        assert changed.status_code == 200 and changed.json()['person_id'] is None
    result = (await client.get(f'/api/v1/assignments/{assignment["id"]}')).json()
    assert result['total'] == 1
    student = result['attempts'][0]['student']
    assert student['birth_date'] == '2013-02-15' and student['gender'] == 'female'
