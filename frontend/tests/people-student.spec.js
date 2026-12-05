import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { SyncStatusBadge, UiIcon } from 'sk-ui'
import { createUser, fetchPersons, fetchSyncRuns, fetchUsers, setPsychologist, updateUser } from '@/api/people'
import { updatePerson } from '@/api/diagnostic'
import PersonEditDialog from '@/components/PersonEditDialog.vue'
import PeopleView from '@/views/admin/PeopleView.vue'

const route = { query: {} }
vi.mock('vue-router', () => ({
  useRoute: () => route,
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

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function () { this.open = true }
  HTMLDialogElement.prototype.close ??= function () { this.open = false }
})

const activeDialog = () => new DOMWrapper(document.querySelector('dialog[open]'))

async function openForm() {
  const wrapper = mount(PeopleView, { attachTo: document.body })
  await flushPromises()
  await wrapper.findAll('button').find((button) => button.text() === 'Создать пользователя').trigger('click')
  const form = activeDialog().get('form')
  const [email, , password] = form.findAll('input')
  await email.setValue('guest@example.org')
  await form.get('[aria-labelledby="new-user-role"]').trigger('click')
  const student = [...document.querySelectorAll('[role="option"]')].find((item) => item.textContent.trim() === 'Ученик')
  student.click()
  await flushPromises()
  return { wrapper, form, password }
}

afterEach(() => {
  route.query = {}
  vi.clearAllMocks()
})

it('показывает состояния синхронизации из API со значками', async () => {
  fetchSyncRuns.mockResolvedValueOnce([
    { id: 1, status: 'running', started_at: '2026-12-05T09:00:00Z', mode: 'full' },
    { id: 2, status: 'success', started_at: '2026-12-05T08:00:00Z', mode: 'full', stats: { persons: 3 } },
    { id: 3, status: 'failed', started_at: '2026-12-05T07:00:00Z', mode: 'full', error: 'Ошибка синхронизации' },
  ])
  const wrapper = mount(PeopleView)
  await flushPromises()
  const badges = wrapper.findAllComponents(SyncStatusBadge)
  expect(badges.map((badge) => [badge.text(), badge.getComponent(UiIcon).props('name')])).toEqual([
    ['идёт', 'refresh'], ['завершена', 'circle-check'], ['ошибка', 'circle-alert'],
  ])
  expect(wrapper.text()).toContain('людей 3')
  expect(wrapper.text()).toContain('Ошибка синхронизации')
  wrapper.unmount()
})

it('назначает роль психолога персоне без учётной записи', async () => {
  fetchPersons.mockResolvedValueOnce({
    total: 1, items: [{ id: 8, user_id: null, full_name: 'Сотрудник', email: 'staff@example.org',
      is_active: true, is_employee: true, is_superuser: false, departments: [] }],
  })
  setPsychologist.mockResolvedValueOnce({ user_id: 14, is_psychologist: true })
  const wrapper = mount(PeopleView)
  await flushPromises()
  const role = wrapper.findAll('[role="switch"]').find((item) => item.text() === 'Психолог: Сотрудник')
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
    expect(form.text()).toContain('Задайте пароль')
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

it('редактирует учётную запись в модальном окне', async () => {
  route.query = { tab: 'users' }
  const user = { id: 8, email: 'guest@example.org', is_active: true, is_superuser: false, person: null }
  fetchUsers.mockResolvedValueOnce({ total: 1, items: [user] })
  updateUser.mockResolvedValueOnce({ ...user, is_active: false })
  const wrapper = mount(PeopleView)
  await flushPromises()
  await wrapper.get('button[aria-label="Редактировать пользователя: guest@example.org"]').trigger('click')
  const dialog = activeDialog()
  expect(dialog.get('h2').text()).toBe('Редактировать пользователя')
  expect(dialog.get('input[type="email"]').element.readOnly).toBe(true)
  await dialog.findAll('[role="switch"]').find((item) => item.text() === 'Доступ к сервису').trigger('click')
  await dialog.get('form').trigger('submit')
  await flushPromises()
  expect(updateUser).toHaveBeenCalledWith(8, { is_active: false })
  expect(wrapper.text()).toContain('Отключён')
  expect(document.querySelector('dialog[open]')).toBeNull()
  wrapper.unmount()
})

describe('редактирование человека не из SkolStream', () => {
  const byLabel = (wrapper, text) => wrapper.findAll('label').find((l) => l.text().startsWith(text)).element.control

  it('отправляет только изменённые поля и пароль', async () => {
    const wrapper = mount(PersonEditDialog, { props: { personId: 9 } })
    await flushPromises()
    const dialog = activeDialog()
    expect(dialog.text()).toContain('Пароль ещё не задан')
    const name = byLabel(dialog, 'Имя')
    name.value = 'Анна'
    name.dispatchEvent(new Event('input'))
    const pass = byLabel(dialog, 'Новый пароль')
    pass.value = 'fixture-pass-123'
    pass.dispatchEvent(new Event('input'))
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(updatePerson).toHaveBeenCalledWith(9, { first_name: 'Анна', password: 'fixture-pass-123' })
    expect(wrapper.emitted('saved')).toHaveLength(1)
    wrapper.unmount()
  })

  it('короткий пароль не отправляется', async () => {
    const wrapper = mount(PersonEditDialog, { props: { personId: 9 } })
    await flushPromises()
    const dialog = activeDialog()
    const pass = byLabel(dialog, 'Новый пароль')
    pass.value = 'short'
    pass.dispatchEvent(new Event('input'))
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(updatePerson).not.toHaveBeenCalled()
    expect(dialog.text()).toContain('не короче 8')
    wrapper.unmount()
  })
})
