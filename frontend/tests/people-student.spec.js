import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createUser, fetchPersons, setPsychologist } from '@/api/people'
import { updatePerson } from '@/api/diagnostic'
import PersonEditCard from '@/components/PersonEditCard.vue'
import PeopleView from '@/views/admin/PeopleView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 } }) }))
vi.mock('@/api/diagnostic', () => ({
  getPerson: vi.fn(async () => ({ id: 9, last_name: 'Гостева', first_name: '', middle_name: '', email: 'guest@example.org', gender: null, birth_date: null, class_id: null, is_student: true, is_employee: false, has_account: true, has_password: false })),
  updatePerson: vi.fn(async (id, body) => ({ id, last_name: 'Гостева', first_name: '', email: 'guest@example.org', ...body })),
  listClasses: vi.fn(async () => []),
}))
vi.mock('@/api/people', () => ({
  createUser: vi.fn(async (body) => ({ email: body.email, has_password: !!body.password, person: { id: 9 } })),
  fetchPersons: vi.fn(async () => ({ items: [], total: 0 })),
  fetchUsers: vi.fn(async () => ({ items: [], total: 0 })),
  fetchPsychologists: vi.fn(async () => []),
  setPsychologist: vi.fn(),
  fetchSyncRuns: vi.fn(async () => []),
  setPersonAdmin: vi.fn(),
  startSync: vi.fn(),
  updateUser: vi.fn(),
}))

async function openForm() {
  const wrapper = mount(PeopleView, { attachTo: document.body })
  await flushPromises()
  const form = wrapper.findAll('form').find((f) => f.text().includes('Создать'))
  const [email, , password] = form.findAll('input')
  await email.setValue('guest@example.org')
  await form.get('[aria-labelledby="new-user-role"]').trigger('click')
  const student = [...document.querySelectorAll('[role="option"]')].find((item) => item.textContent.trim() === 'Ученик')
  student.click()
  await flushPromises()
  return { wrapper, form, password }
}

afterEach(() => vi.clearAllMocks())

it('назначает роль психолога персоне без учётной записи', async () => {
  fetchPersons.mockResolvedValueOnce({
    total: 1, items: [{ id: 8, user_id: null, full_name: 'Сотрудник', email: 'staff@example.org',
      is_active: true, is_employee: true, is_superuser: false, departments: [] }],
  })
  setPsychologist.mockResolvedValueOnce({ user_id: 14, is_psychologist: true })
  const wrapper = mount(PeopleView)
  await flushPromises()
  const role = wrapper.findAll('[role="switch"]').find((item) => item.text() === 'Психолог')
  expect(role.attributes('aria-checked')).toBe('false')
  await role.trigger('click')
  await flushPromises()
  expect(setPsychologist).toHaveBeenCalledWith('persons', 8, true)
  expect(role.attributes('aria-checked')).toBe('true')
  wrapper.unmount()
})

describe('новый ученик не из SkolStream', () => {
  it('без пароля не создаётся', async () => {
    const { wrapper, form, password } = await openForm()
    expect(password.attributes('required')).toBeDefined()
    await form.trigger('submit')
    await flushPromises()
    expect(createUser).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Задайте пароль')
    wrapper.unmount()
  })

  it('с паролем создаётся и отмечается учеником', async () => {
    const { wrapper, form, password } = await openForm()
    await password.setValue('fixture-pass-123')
    await form.trigger('submit')
    await flushPromises()
    expect(createUser.mock.calls[0][0]).toMatchObject({ email: 'guest@example.org', password: 'fixture-pass-123', is_employee: false })
    expect(updatePerson).toHaveBeenCalledWith(9, { is_student: true })
    wrapper.unmount()
  })
})

describe('редактирование человека не из SkolStream', () => {
  const byLabel = (wrapper, text) => wrapper.findAll('label').find((l) => l.text().startsWith(text)).element.control

  it('отправляет только изменённые поля и пароль', async () => {
    const wrapper = mount(PersonEditCard, { props: { personId: 9 } })
    await flushPromises()
    expect(wrapper.text()).toContain('Пароль не задан')
    const name = byLabel(wrapper, 'Имя')
    name.value = 'Анна'
    name.dispatchEvent(new Event('input'))
    const pass = byLabel(wrapper, 'Новый пароль')
    pass.value = 'fixture-pass-123'
    pass.dispatchEvent(new Event('input'))
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(updatePerson).toHaveBeenCalledWith(9, { first_name: 'Анна', password: 'fixture-pass-123' })
    expect(wrapper.emitted('saved')).toHaveLength(1)
  })

  it('короткий пароль не отправляется', async () => {
    const wrapper = mount(PersonEditCard, { props: { personId: 9 } })
    await flushPromises()
    const pass = byLabel(wrapper, 'Новый пароль')
    pass.value = 'short'
    pass.dispatchEvent(new Event('input'))
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(updatePerson).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('не короче 8')
  })
})
