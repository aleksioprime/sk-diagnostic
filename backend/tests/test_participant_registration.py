from uuid import uuid4

from sk_common.people.models import Person, User
from sqlalchemy import func, select

from tests.conftest import other_client
from tests.helpers import login_psychologist, motivation_test

API = '/api/v1'


async def test_register_participant_without_an_account_and_pass_by_qr(db, client):
    await login_psychologist(db, client)
    method = await motivation_test(db)
    existing = Person(last_name='Миронова', first_name='Анна', middle_name='Петровна')
    db.add(existing)
    await db.commit()
    person = {'registration_id': uuid4().hex, 'full_name': '  Орлова  Юлия Александровна '}

    similar = await client.get(f'{API}/participants/suggestions', params={'q': 'Мирнова Ана'})
    assert similar.status_code == 200 and similar.json()[0]['person_id'] == existing.id
    response = await client.post(
        f'{API}/assignments',
        json={
            'test_id': method.id,
            'person_ids': [existing.id],
            'new_participants': [person],
        },
    )
    assert response.status_code == 201
    assignment = response.json()
    assignment_path = f'{API}/assignments/{assignment["id"]}'
    assert assignment['total'] == 2
    created = next(item for item in assignment['attempts'] if item['student']['person_id'] != existing.id)
    created_id = created['student']['person_id']
    assert created['student']['full_name'] == 'Орлова Юлия Александровна'
    assert not await db.scalar(select(User.id).where(User.person_id == created_id))

    repeated = await client.post(f'{assignment_path}/students', json={'new_participants': [person]})
    assert repeated.status_code == 200 and repeated.json()['total'] == 2
    assert await db.scalar(select(func.count(Person.id)).where(Person.last_name == 'Орлова')) == 1
    similar = await client.get(
        f'{API}/participants/suggestions',
        params={
            'q': 'Орлва Юлия',
            'assignment_id': assignment['id'],
        },
    )
    assert similar.json()[0]['person_id'] == created_id and similar.json()[0]['enrolled'] is True

    issuance = await client.post(f'{API}/attempts/{created["id"]}/personal-access')
    assert issuance.status_code == 200
    path = f'{API}/personal-attempts/{created["id"]}'
    async with other_client(client) as attendee:
        redeemed = await attendee.post(f'{path}/redeem', json={'code': issuance.json()['code']})
        assert redeemed.status_code == 200 and redeemed.json()['needs_birth_date'] and redeemed.json()['needs_gender']
        start = await attendee.post(f'{path}/start', json={'birth_date': '2013-04-15', 'gender': 'female'})
        assert start.status_code == 200 and not start.json()['needs_gender']
        for question in start.json()['questions']:
            answer = {'scale_option_id': question['scale_options'][0]['id']}
            assert (await attendee.put(f'{path}/answers/{question["id"]}', json=answer)).status_code == 200
        assert (await attendee.post(f'{path}/submit')).status_code == 204
        assert (await attendee.get(f'{API}/auth/me')).status_code == 401
    result = (await client.get(f'{API}/attempts/{created["id"]}')).json()
    assert result['result_status'] == 'calculated' and result['student']['gender'] == 'female'
    assert (await db.get(Person, created_id)).gender is None


async def test_failed_assignment_does_not_save_unattached_person(db, client):
    await login_psychologist(db, client)
    method = await motivation_test(db)
    draft = {'registration_id': str(uuid4()), 'full_name': 'Орлова Юлия'}
    invalid = await client.post(
        f'{API}/assignments',
        json={
            'test_id': method.id,
            'person_ids': [1],
            'new_participants': [draft],
        },
    )
    assert invalid.status_code == 400
    assert not await db.scalar(select(Person.id).where(Person.last_name == 'Орлова'))
