from sk_common.people.models import PERSON_SOURCE_SKOLSTREAM, Person
from sk_common.testing import login_as

from app.modules.attempts.models import Assignment
from tests.conftest import other_client
from tests.helpers import login_psychologist, login_student, ranking_test, school_class

BASE = '/api/v1/assignments'


async def test_assignment_access_is_scoped_to_author_and_editors(db, client):
    author = await login_psychologist(db, client)
    test = await ranking_test(db)
    study_class, pupils = await school_class(db, students=1)
    response = await client.post(BASE, json={'test_id': test.id, 'class_id': study_class.id})
    assert response.status_code == 201
    assignment = response.json()
    url = f'{BASE}/{assignment["id"]}'
    attempt_id = assignment['attempts'][0]['id']
    attempt_url = f'/api/v1/attempts/{attempt_id}'

    async with other_client(client) as colleague, other_client(client) as teacher, other_client(client) as pupil:
        editor = await login_psychologist(db, colleague, email='editor@example.org')
        outsider = await login_as(db, teacher, email='teacher@example.org')
        await login_student(db, pupil, pupils[0])

        assert (await colleague.get(BASE)).json() == []
        requests = [
            ('GET', url, None),
            ('GET', f'{url}/editors', None),
            ('GET', f'{url}/export.xlsx', None),
            ('GET', f'/api/v1/participants?assignment_id={assignment["id"]}', None),
            ('PATCH', url, {'title': 'Другая'}),
            ('DELETE', url, None),
            ('POST', f'{url}/students', {'person_ids': [pupils[0].id]}),
            ('POST', f'{url}/sync', None),
            ('POST', f'{url}/recalculate', None),
            ('POST', f'{url}/personal-access', None),
            ('GET', attempt_url, None),
            ('PUT', f'{attempt_url}/birth-date', {'birth_date': '2013-04-15'}),
            ('POST', f'{attempt_url}/recalculate', None),
            ('DELETE', attempt_url, None),
            ('POST', f'{attempt_url}/personal-access', None),
            ('DELETE', f'{attempt_url}/personal-access', None),
        ]
        for method, route, body in requests:
            response = await colleague.request(method, route, json=body)
            assert response.status_code == 404, (method, route, response.text)

        access_url = f'{url}/editors'
        initial = (await client.get(access_url)).json()
        assert initial['can_manage'] and initial['editors_only'] and initial['editors'] == []
        assert initial['author']['user_id'] == author.id
        assert [user['user_id'] for user in initial['available']] == [editor.id]
        assert (await teacher.get(url)).status_code == 403
        assert (await client.put(access_url, json={'editors_only': True, 'user_ids': [outsider.id]})).status_code == 400

        assert (await client.put(access_url, json={'editors_only': True, 'user_ids': [editor.id]})).status_code == 200
        assert [item['id'] for item in (await colleague.get(BASE)).json()] == [assignment['id']]
        settings = (await colleague.get(access_url)).json()
        assert not settings['can_manage'] and [user['user_id'] for user in settings['editors']] == [editor.id]
        assert (await colleague.put(access_url, json={'editors_only': False, 'user_ids': []})).status_code == 403
        assert (await colleague.patch(url, json={'title': 'Общее исследование'})).status_code == 200
        assert (await colleague.get(f'{url}/export.xlsx')).status_code == 200
        assert (await colleague.post(f'{attempt_url}/personal-access')).status_code == 200

        assert (await client.put(access_url, json={'editors_only': True, 'user_ids': []})).status_code == 200
        assert (await colleague.get(BASE)).json() == []
        assert (await colleague.get(attempt_url)).status_code == 404
        assert (await pupil.get(f'/api/v1/my/attempts/{attempt_id}')).status_code == 200


async def test_admin_can_restrict_an_imported_assignment(db, client):
    editor = await login_psychologist(db, client)
    test = await ranking_test(db)
    assignment = Assignment(test_id=test.id, title='Перенесённая выдача')
    db.add(assignment)
    await db.commit()
    url = f'{BASE}/{assignment.id}'
    access_url = f'{url}/editors'
    assert (await client.get(url)).status_code == 200
    assert (await client.get(access_url)).json()['editors_only'] is False
    assert (await client.put(access_url, json={'editors_only': True, 'user_ids': [editor.id]})).status_code == 403
    async with other_client(client) as admin:
        await login_as(db, admin, email='admin@example.org', is_superuser=True)
        assert (await admin.put(access_url, json={'editors_only': True, 'user_ids': [editor.id]})).status_code == 200
        assert (await client.get(url)).status_code == 200
        # Удаление глобальной роли отзывает доступ, включая ранее выданное разрешение.
        assert (await admin.put('/api/v1/psychologists', json={'person_ids': []})).status_code == 200
        assert (await client.get(url)).status_code == 403
        assert (await admin.get(access_url)).json()['editors'] == []
        assert (await admin.get(url)).status_code == 200


async def test_people_admin_can_assign_psychologist_before_first_login(db, client):
    await login_as(db, client, email='admin@example.org', is_superuser=True)
    person = Person(
        source=PERSON_SOURCE_SKOLSTREAM,
        first_name='Психолог',
        last_name='Школьный',
        email='staff@example.org',
        is_employee=True,
    )
    db.add(person)
    await db.commit()
    url = f'/api/v1/people/persons/{person.id}/psychologist'

    granted = await client.put(url, json={'is_psychologist': True})
    assert granted.status_code == 200
    user_id = granted.json()['user_id']
    assert granted.json()['is_psychologist'] is True
    assert (await client.put(url, json={'is_psychologist': True})).json() == granted.json()
    assert [row['user_id'] for row in (await client.get('/api/v1/psychologists')).json()] == [user_id]

    test = await ranking_test(db)
    _, pupils = await school_class(db, students=1)
    async with other_client(client) as colleague:
        user = await login_student(db, colleague, person)
        assert user.id == user_id
        response = await colleague.post(BASE, json={'test_id': test.id, 'person_ids': [pupils[0].id]})
        assert response.status_code == 201
        editors_url = f'{BASE}/{response.json()["id"]}/editors'
        config = (await colleague.get(editors_url)).json()
        assert config['author']['user_id'] == user_id and config['editors'] == []
        assert (await colleague.put(url, json={'is_psychologist': False})).status_code == 403
        revoked = await client.put(f'/api/v1/people/users/{user_id}/psychologist', json={'is_psychologist': False})
        assert revoked.json() == {'user_id': user_id, 'is_psychologist': False}
        assert (await colleague.get(BASE)).status_code == 403
