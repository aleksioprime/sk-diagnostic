import asyncio
from datetime import datetime, timedelta

from sk_common.security import hash_secret, new_secret, now_utc
from sqlalchemy import select

from app.modules.attempts.models import STATUS_SUBMITTED, Answer, Attempt, RankingItem, Result
from tests.conftest import other_client
from tests.helpers import login_psychologist, ranking_test, school_class


async def test_personal_qr_is_one_time_and_cleans_up_with_attempt(db, client):
    await login_psychologist(db, client)
    method = await ranking_test(db)
    method.needs_birth_date = True
    method.scoring_script = 'return { age: data.student.age, count: data.answers.length }'
    _, people = await school_class(db, students=2)
    payload = {'test_id': method.id, 'person_ids': [p.id for p in people]}
    assignment = await client.post('/api/v1/assignments', json=payload)
    assert assignment.status_code == 201
    created = assignment.json()
    assignment_path = f'/api/v1/assignments/{created["id"]}'
    first, other = (item['id'] for item in created['attempts'])
    staff_path = f'/api/v1/attempts/{first}'
    access_path = staff_path + '/personal-access'
    personal = f'/api/v1/personal-attempts/{first}'

    async with other_client(client) as pupil, other_client(client) as second_browser:
        assert (await pupil.post(access_path)).status_code == 401
        assert (await pupil.delete(staff_path)).status_code == 401
        assert (await pupil.delete(assignment_path)).status_code == 401
        issued = await client.post(access_path)
        assert issued.status_code == 200 and issued.headers['cache-control'] == 'no-store'
        code = {'code': issued.json()['code']}
        assert (await pupil.get(personal)).status_code == 404
        assert (await pupil.post(f'/api/v1/personal-attempts/{other}/redeem', json=code)).status_code == 404
        responses = await asyncio.gather(
            pupil.post(personal + '/redeem', json=code), second_browser.post(personal + '/redeem', json=code)
        )
        assert sorted(response.status_code for response in responses) == [200, 404]
        winner = pupil if responses[0].is_success else second_browser
        assert 'HttpOnly' in next(response for response in responses if response.is_success).headers['set-cookie']
        assert (await winner.get('/api/v1/auth/me')).status_code == 401
        assert (await winner.get('/api/v1/my/attempts')).status_code == 401
        assert (await winner.get(f'/api/v1/personal-attempts/{other}')).status_code == 404

        started = await winner.post(personal + '/start', json={'birth_date': '2013-04-15'})
        assert started.status_code == 200
        assert all(person.birth_date is None for person in people)
        await db.refresh(people[0])
        assert people[0].birth_date is None
        question = started.json()['questions'][0]
        answer = {'ranking': [item['id'] for item in question['options']]}
        assert (await winner.put(f'{personal}/answers/{question["id"]}', json=answer)).status_code == 200
        assert (await winner.get(personal)).json()['answers'][0]['ranking_ids'] == answer['ranking']
        assert (await winner.post(personal + '/submit')).status_code == 204
        assert (await winner.get(personal)).json()['status'] == 'submitted'
        assert (await winner.post(personal + '/submit')).status_code == 409
        assert (await client.post(access_path)).status_code == 409
        detail = (await client.get(staff_path)).json()
        assert detail['result_status'] == 'calculated' and detail['result']['count'] == 1
        assert (await client.delete(staff_path)).status_code == 204
        assert (await winner.get(personal)).status_code == 404

    assert not await db.scalar(select(Answer.id).where(Answer.attempt_id == first))
    assert not await db.scalar(select(Result.id).where(Result.attempt_id == first))
    assert not await db.scalar(select(RankingItem.id))
    readded = await client.post(assignment_path + '/students', json={'person_ids': [people[0].id]})
    new_attempt = readded.json()['attempts'][0]['id']
    assert new_attempt != first and new_attempt != other
    assert (await client.delete(assignment_path)).status_code == 204
    assert (await client.get(assignment_path)).status_code == 404
    assert (await client.get(f'/api/v1/attempts/{new_attempt}')).status_code == 404
    assert (await client.get(f'/api/v1/attempts/{other}')).status_code == 404
    assert (await client.delete(assignment_path)).status_code == 404


async def test_personal_qr_reissue_revoke_and_expiry(db, client):
    await login_psychologist(db, client)
    method = await ranking_test(db)
    _, people = await school_class(db, students=1)
    response = await client.post('/api/v1/assignments', json={'test_id': method.id, 'person_ids': [people[0].id]})
    created = response.json()
    aid = created['attempts'][0]['id']
    access = f'/api/v1/attempts/{aid}/personal-access'
    path = f'/api/v1/personal-attempts/{aid}'
    code = (await client.post(access)).json()['code']
    async with other_client(client) as pupil:
        assert (await pupil.post(path + '/redeem', json={'code': code})).status_code == 200
        assert (await pupil.get(path)).status_code == 200
        replacement = (await client.post(access)).json()['code']
        assert replacement != code
        assert (await pupil.post(path + '/redeem', json={'code': code})).status_code == 404
        assert (await pupil.get(path)).status_code == 404
        assert (await pupil.post(path + '/redeem', json={'code': replacement})).status_code == 200
        assert (await client.delete(access)).status_code == 204
        assert (await pupil.get(path)).status_code == 404
        expiry_code = (await client.post(access)).json()['code']
        attempt = await db.get(Attempt, aid)
        attempt.personal_access_until = now_utc() - timedelta(seconds=1)
        await db.commit()
        assert (await pupil.post(path + '/redeem', json={'code': expiry_code})).status_code == 404
        await client.patch(f'/api/v1/assignments/{created["id"]}', json={'is_active': False})
        assert (await client.post(access)).status_code == 409


async def test_batch_print_respects_active_sessions_and_assignment_roster(db, client):
    await login_psychologist(db, client)
    method = await ranking_test(db)
    school, people = await school_class(db, students=5)
    created = (await client.post('/api/v1/assignments', json={'test_id': method.id, 'class_id': school.id})).json()
    assignment_path = f'/api/v1/assignments/{created["id"]}'
    print_path = assignment_path + '/personal-access'
    attempt_ids = {row['student']['person_id']: row['id'] for row in created['attempts']}
    unissued, previous, activated, completed, _ = [attempt_ids[person.id] for person in people]
    submitted = await db.get(Attempt, completed)
    submitted.status = STATUS_SUBMITTED
    people[4].is_active = False
    await db.commit()
    deadline = now_utc() + timedelta(minutes=30)
    assert (await client.patch(assignment_path, json={'closes_at': deadline.isoformat()})).status_code == 200

    async def individual_code(attempt_id):
        response = await client.post(f'/api/v1/attempts/{attempt_id}/personal-access')
        return response.json()['code']

    previous_code = await individual_code(previous)
    active_code = await individual_code(activated)
    active_path = f'/api/v1/personal-attempts/{activated}'
    other_assignment = (
        await client.post('/api/v1/assignments', json={'test_id': method.id, 'person_ids': [people[0].id]})
    ).json()
    other_attempt = other_assignment['attempts'][0]['id']
    other_code = await individual_code(other_attempt)

    async with other_client(client) as pupil, other_client(client) as new_pupil:
        assert (await pupil.post(print_path)).status_code == 401
        assert (await pupil.post(active_path + '/redeem', json={'code': active_code})).status_code == 200
        response, repeated = await asyncio.gather(client.post(print_path), client.post(print_path))
        assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
        batch = response.json()
        assert repeated.json() == batch
        assert datetime.fromisoformat(batch['expires_at']) == deadline
        assert batch['active_sessions'] == 1
        assert batch['unavailable_codes'] == 0
        assert [row['attempt_id'] for row in batch['codes']] == [unissued, previous]
        assert [row['full_name'] for row in batch['codes']] == [people[0].full_name, people[1].full_name]
        assert (await pupil.get(active_path)).status_code == 200
        assert batch['codes'][1]['code'] == previous_code

        expiring = await db.get(Attempt, unissued, populate_existing=True)
        expiring.personal_access_until = now_utc() - timedelta(seconds=1)
        await db.commit()
        reprint = (await client.post(print_path)).json()
        assert reprint['codes'][0]['code'] != batch['codes'][0]['code']
        assert reprint['codes'][1] == batch['codes'][1]
        for row in reprint['codes']:
            path = f'/api/v1/personal-attempts/{row["attempt_id"]}/redeem'
            assert (await new_pupil.post(path, json={'code': row['code']})).status_code == 200
        assert (
            await new_pupil.post(f'/api/v1/personal-attempts/{other_attempt}/redeem', json={'code': other_code})
        ).status_code == 200
        await client.patch(assignment_path, json={'is_active': False})
        assert (await client.post(print_path)).status_code == 409


async def test_batch_print_preserves_legacy_code_without_seed(db, client):
    await login_psychologist(db, client)
    method = await ranking_test(db)
    school, _ = await school_class(db, students=1)
    created = (await client.post('/api/v1/assignments', json={'test_id': method.id, 'class_id': school.id})).json()
    attempt_id = created['attempts'][0]['id']
    attempt = await db.get(Attempt, attempt_id)
    code = new_secret()
    attempt.personal_code_hash = hash_secret(code)
    attempt.personal_access_until = now_utc() + timedelta(minutes=5)
    await db.commit()

    response = await client.post(f'/api/v1/assignments/{created["id"]}/personal-access')
    assert response.status_code == 200
    assert response.json()['unavailable_codes'] == 1
    assert response.json()['codes'] == []

    async with other_client(client) as pupil:
        redeem = await pupil.post(f'/api/v1/personal-attempts/{attempt_id}/redeem', json={'code': code})
        assert redeem.status_code == 200
