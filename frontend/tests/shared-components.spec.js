import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import QRCode from 'qrcode'
import * as api from '@/api/diagnostic'
import AssignmentParticipantPicker from '@/components/AssignmentParticipantPicker.vue'
import MotivationResult from '@/components/results/MotivationResult.vue'
import AssignmentListView from '@/views/assignments/AssignmentListView.vue'
import AssignmentView from '@/views/assignments/AssignmentView.vue'

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function () { this.open = true }
  HTMLDialogElement.prototype.close ??= function () { this.open = false }
})

const push = vi.fn()
vi.mock('vue-router', () => ({
  RouterLink: { template: '<a><slot /></a>' },
  useRoute: () => ({ query: {} }),
  useRouter: () => ({
    push,
    resolve: ({ name, params, hash }) => {
      if (name === 'guest-attempt') return { href: `/take/${params.token}` }
      if (name === 'personal-attempt') return { href: `/take/personal/${params.id}${hash}` }
      return { href: '/my' }
    },
  }),
}))
vi.mock('qrcode', () => ({ default: { toDataURL: vi.fn(async () => 'data:image/png;base64,test') } }))
vi.mock('@/api/diagnostic', () => ({
  listAssignments: vi.fn(async () => []),
  listTests: vi.fn(async () => []),
  listClasses: vi.fn(async () => [{ id: 1, name: '5А', students_count: 2 }]),
  createAssignment: vi.fn(async () => ({ id: 7 })),
  getAssignment: vi.fn(),
  getAssignmentEditors: vi.fn(),
  setAssignmentEditors: vi.fn(),
  setAttemptBirthDate: vi.fn(),
  issuePrintCodes: vi.fn(),
  deleteAssignment: vi.fn(),
  deleteAttempt: vi.fn(),
  issuePersonalAccess: vi.fn(),
  revokePersonalAccess: vi.fn(),
  syncAssignment: vi.fn(),
  addStudents: vi.fn(),
  listParticipants: vi.fn(async () => [
    { person_id: 8, full_name: 'Иванова Анна', class_name: '5А' },
    { person_id: 9, full_name: 'Иванов Пётр', class_name: '5А' },
  ]),
  suggestParticipants: vi.fn(async () => []),
  exportUrl: (id) => `/api/v1/assignments/${id}/export.xlsx`,
}))

async function openForm() {
  const wrapper = mount(AssignmentListView, { attachTo: document.body })
  await flushPromises()
  await wrapper.findAll('button').find((b) => b.text() === 'Создать выдачу').trigger('click')
  return { wrapper, dialog: openDialog() }
}

const openDialog = () => new DOMWrapper(document.querySelector('dialog[open]'))

async function openActions(wrapper) {
  await wrapper.get('button[aria-haspopup="menu"]').trigger('click')
  return wrapper.get('[role="menu"]')
}

async function chooseOption(trigger, label) {
  await trigger.trigger('click')
  const menu = document.getElementById(trigger.attributes('aria-controls'))
  const option = [...menu.querySelectorAll('[role="option"]')].find((item) => item.textContent.trim() === label)
  await new DOMWrapper(option).trigger('click')
}

async function chooseParticipant(dialog) {
  await dialog.get('input[type="search"]').setValue('Иванова Анна')
  const match = () => dialog.findAll('label').find((label) => label.text().includes('Иванова Анна'))
  await vi.waitFor(() => expect(match()).toBeDefined())
  await match().get('input[type="checkbox"]').setValue(true)
}

describe('выдача методики', () => {
  afterEach(() => vi.clearAllMocks())

  it('без методики не отправляет форму и показывает ошибку', async () => {
    const { wrapper, dialog } = await openForm()
    await dialog.get('form').trigger('submit')
    expect(api.createAssignment).not.toHaveBeenCalled()
    expect(dialog.get('[role="alert"]').text()).toBe('Выберите методику')
    expect(dialog.get('[aria-labelledby="assignment-method-label"]').attributes('aria-invalid')).toBe('true')
    wrapper.unmount()
  })

  it('отправляет выбранные методику и класс', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await chooseOption(dialog.get('[aria-labelledby="assignment-class-label"]'), '5А (2 уч.)')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, class_id: 1, title: '' })
    expect(push).toHaveBeenCalledWith({ name: 'assignment', params: { id: 7 } })
    wrapper.unmount()
  })

  it('выдаёт диагностику выбранным людям по результатам поиска', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await dialog.get('[value="people"]').setValue(true)
    await chooseParticipant(dialog)
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.listParticipants).toHaveBeenCalledWith(expect.objectContaining({ q: 'Иванова Анна', offset: 0 }), expect.any(AbortSignal))
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, person_ids: [8], title: '' })
    wrapper.unmount()
  })

  it('выбирает похожую запись вместо создания персоны', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    api.suggestParticipants.mockResolvedValueOnce([{ person_id: 8, full_name: 'Иванова Анна', enrolled: false }])
    const { wrapper, dialog } = await openForm()
    await dialog.get('[value="people"]').setValue(true)
    await dialog.findAll('button').find((button) => button.text() === 'Новая персона').trigger('click')
    const nested = new DOMWrapper([...document.querySelectorAll('dialog[open]')].at(-1))
    await nested.get('input').setValue('Иванова Ана')
    const match = '[aria-label="Выбрать: Иванова Анна"]'
    await vi.waitFor(() => expect(nested.find(match).exists()).toBe(true))
    await nested.get(match).trigger('click')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, person_ids: [8], title: '' })
    wrapper.unmount()
  })

  it('отправляет новую персону вместе с именной выдачей', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await dialog.get('[value="people"]').setValue(true)
    await dialog.findAll('button').find((button) => button.text() === 'Новая персона').trigger('click')
    const nested = new DOMWrapper([...document.querySelectorAll('dialog[open]')].at(-1))
    await nested.get('input').setValue('Миронова Анна')
    await vi.waitFor(() => expect(nested.get('button[type="submit"]').element.disabled).toBe(false))
    await nested.get('form').trigger('submit')
    expect(dialog.text()).toContain('Выбрано: 1')
    expect(api.createAssignment).not.toHaveBeenCalled()
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({
      test_id: 3, person_ids: [], title: '',
      new_participants: [{ full_name: 'Миронова Анна', registration_id: expect.any(String) }],
    })
    wrapper.unmount()
  })

  it('создаёт выдачу по ссылке с необязательным ФИО', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await dialog.get('[value="guest"]').setValue(true)
    await chooseOption(dialog.get('[aria-labelledby="assignment-name-policy-label"]'), 'По желанию')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, guest_name_policy: 'optional', title: '' })
    wrapper.unmount()
  })
})

describe('состав класса в выдаче', () => {
  afterEach(() => vi.clearAllMocks())

  const assignment = { id: 7, title: 'Выдача', class_id: 1, is_active: true, attempts: [], total: 0, submitted: 0 }

  it('показывает все столбцы методики до первого расчёта', async () => {
    const summary_columns = ['Уровень', 'Сумма баллов', 'Интерпретация', 'Познавательная активность', 'Тревожность']
    const attempt = { id: 9, status: 'assigned', summary: {}, student: { person_id: 2, full_name: 'Участник' } }
    api.getAssignment.mockResolvedValueOnce({ ...assignment, attempts: [attempt], summary_columns })
    const wrapper = mount(AssignmentView, { props: { id: '7' } })
    await flushPromises()
    const table = wrapper.get('table')
    expect(table.findAll('th').map((header) => header.text())).toEqual([
      'Ученик', 'Статус', ...summary_columns, 'Действия',
    ])
    const resultCells = table.findAll('tbody td').slice(2, -1)
    expect(resultCells.map((cell) => cell.get('div').text())).toEqual(summary_columns.map(() => ''))
    wrapper.unmount()
  })

  it('объясняет психологу, кто управляет доступом к выдаче без автора', async () => {
    api.getAssignment.mockResolvedValueOnce(assignment)
    api.getAssignmentEditors.mockResolvedValueOnce({
      can_manage: false, editors_only: false, author: null, editors: [], available: [],
    })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    const menu = await openActions(wrapper)
    await menu.findAll('[role="menuitem"]').find((item) => item.text() === 'Редакторы выдачи').trigger('click')
    await flushPromises()
    const dialog = openDialog()
    expect(dialog.text()).toContain('У этой выдачи не указан автор. Список редакторов меняет администратор.')
    expect(dialog.text()).toContain('Выдачу видят все психологи.')
    expect(dialog.find('[role="switch"]').exists()).toBe(false)
    expect(dialog.find('button[type="submit"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('ограничивает доступ к выдаче выбранными психологами из меню действий', async () => {
    api.getAssignment.mockResolvedValueOnce(assignment)
    api.getAssignmentEditors.mockResolvedValueOnce({
      can_manage: true, editors_only: false, author: { user_id: 5, full_name: 'Автор' },
      editors: [], available: [{ user_id: 6, full_name: 'Психолог' }],
    })
    api.setAssignmentEditors.mockResolvedValueOnce({})
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    const menu = await openActions(wrapper)
    await menu.findAll('[role="menuitem"]').find((item) => item.text() === 'Редакторы выдачи').trigger('click')
    await flushPromises()
    const dialog = openDialog()
    expect(api.getAssignmentEditors).toHaveBeenCalledWith('7')
    expect(dialog.text()).toContain('Выдачу видят все психологи.')
    await dialog.get('[role="switch"]').trigger('click')
    await dialog.get('input[type="checkbox"]').setValue(true)
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.setAssignmentEditors).toHaveBeenCalledWith('7', { editors_only: true, user_ids: [6] })
    expect(wrapper.get('[role="status"]').text()).toBe('Доступ к выдаче обновлён')
    expect(document.querySelector('dialog[open]')).toBeNull()
    wrapper.unmount()
  })

  it.each([
    [null, '/my'],
    ['public-token', '/take/public-token'],
  ])('показывает QR-код и адрес для выдачи с публичным токеном %s', async (publicToken, path) => {
    api.getAssignment.mockResolvedValueOnce({ ...assignment, public_token: publicToken })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    const menu = await openActions(wrapper)
    expect(menu.get('a').attributes('href')).toBe('/api/v1/assignments/7/export.xlsx')
    await menu.findAll('button').find((button) => button.text() === 'QR-код для входа').trigger('click')
    await flushPromises()
    const dialog = openDialog()
    const url = window.location.origin + path
    expect(QRCode.toDataURL).toHaveBeenCalledWith(url, { width: 640, margin: 4 })
    expect(dialog.get('img').attributes('src')).toBe('data:image/png;base64,test')
    expect(dialog.get('a').attributes('href')).toBe(url)
    expect(dialog.get('a').text()).toBe(url)
    wrapper.unmount()
  })

  it('показывает новых учеников и число добавленных', async () => {
    api.getAssignment.mockResolvedValueOnce(assignment)
    api.syncAssignment.mockResolvedValueOnce({
      ...assignment,
      added: 1,
      total: 1,
      attempts: [{ id: 9, student: { person_id: 2, full_name: 'Новый ученик' }, summary: {}, status: 'assigned' }],
    })
    const wrapper = mount(AssignmentView, { props: { id: '7' } })
    await flushPromises()
    await wrapper.findAll('button').find((button) => button.text() === 'Синхронизировать класс').trigger('click')
    await flushPromises()
    expect(api.syncAssignment).toHaveBeenCalledWith('7')
    expect(wrapper.get('[role="status"]').text()).toBe('Добавлено учеников: 1')
    expect(wrapper.get('table').text()).toContain('Новый ученик')
    wrapper.unmount()
  })

  it('добавляет дату рождения из строки участника в выдаче', async () => {
    const attempt = { id: 9, status: 'assigned', summary: {}, student: { person_id: 2, full_name: 'Новый ученик' } }
    api.getAssignment.mockResolvedValueOnce({ ...assignment, needs_birth_date: true, attempts: [attempt] })
    api.setAttemptBirthDate.mockResolvedValueOnce({ birth_date: '2013-04-15' })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    expect(wrapper.text()).toContain('нет даты рождения')
    await wrapper.get('button[title="Изменить дату рождения"]').trigger('click')
    const dialog = openDialog()
    expect(dialog.text()).toContain('Новый ученик')
    expect(dialog.get('button[type="submit"]').element.disabled).toBe(true)
    await dialog.get('input[type="date"]').setValue('2013-04-15')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.setAttemptBirthDate).toHaveBeenCalledWith(9, '2013-04-15')
    expect(wrapper.get('[role="status"]').text()).toBe('Дата рождения сохранена')
    expect(wrapper.find('button[title="Изменить дату рождения"]').exists()).toBe(false)
    expect(document.querySelector('dialog[open]')).toBeNull()
    wrapper.unmount()
  })

  it.each([false, true])('показывает персональную ссылку и позволяет отозвать доступ (доступ до выпуска: %s)', async (hasAccess) => {
    const attempt = {
      id: 9, status: 'assigned', summary: {}, has_personal_access: hasAccess,
      student: { person_id: 2, full_name: 'Новый ученик' },
    }
    api.getAssignment.mockResolvedValueOnce({ ...assignment, attempts: [attempt] })
    api.issuePersonalAccess.mockResolvedValueOnce({ code: 'code', expires_at: '2026-12-02T10:00:00Z' })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    await wrapper.get('button[title="Личный QR-код"]').trigger('click')
    const dialog = openDialog()
    expect(dialog.find('a').exists()).toBe(false)
    expect(dialog.get('.aspect-square').find('svg').exists()).toBe(true)
    expect(dialog.findAll('p')[1].text()).toBe(hasAccess ? 'Прежний доступ отключится, а ответы останутся' : '')
    const issueLabel = hasAccess ? 'Выдать новый код' : 'Выдать код'
    await dialog.findAll('button').find((button) => button.text() === issueLabel).trigger('click')
    await flushPromises()
    expect(api.issuePersonalAccess).toHaveBeenCalledWith(9)
    expect(dialog.get('a').attributes('href')).toBe(`${window.location.origin}/take/personal/9#code`)
    expect(dialog.get('a').text()).toBe('Ссылка на прохождение')
    expect(dialog.findAll('p').map((paragraph) => paragraph.text())).toEqual([
      'Новый ученик', expect.stringMatching(/^Действует до /),
    ])
    await dialog.findAll('button').find((button) => button.text() === 'Отозвать доступ').trigger('click')
    await flushPromises()
    expect(api.revokePersonalAccess).toHaveBeenCalledWith(9)
    expect(dialog.find('img').exists()).toBe(false)
    expect(dialog.get('[role="status"]').text()).toBe('Личный доступ отозван.')
    wrapper.unmount()
  })

  it('повторно печатает те же личные QR-коды после открытия окна', async () => {
    const attempt = { id: 9, status: 'assigned', summary: {}, student: { person_id: 2, full_name: 'Новый ученик' } }
    api.getAssignment.mockResolvedValueOnce({ ...assignment, attempts: [attempt] })
    const batch = {
      expires_at: new Date(Date.now() + 60000).toISOString(), active_sessions: 1,
      codes: [9, 10, 11, 12].map((id) => ({ attempt_id: id, full_name: `Участник ${id}`, code: `code-${id}` })),
    }
    api.issuePrintCodes.mockResolvedValueOnce(batch).mockResolvedValueOnce(batch)
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    try {
      await flushPromises()
      await wrapper.findAll('button').find((button) => button.text() === 'Распечатать личные QR-коды').trigger('click')
      const dialog = openDialog()
      expect(api.issuePrintCodes).not.toHaveBeenCalled()
      await dialog.findAll('button').find((button) => button.text() === 'Подготовить коды').trigger('click')
      await flushPromises()
      expect(dialog.findAll('figcaption').map((caption) => caption.text())).toEqual([
        'Участник 9', 'Участник 10', 'Участник 11', 'Участник 12',
      ])
      const sheet = document.querySelector('.personal-qr-sheet')
      expect(sheet.querySelectorAll('.personal-qr-sheet-row')).toHaveLength(2)
      for (const image of sheet.querySelectorAll('img')) image.decode = vi.fn(async () => {})
      const printButton = dialog.findAll('button').find((button) => button.text() === 'Распечатать')
      await printButton.trigger('click')
      await flushPromises()
      await printButton.trigger('click')
      await flushPromises()
      expect(print).toHaveBeenCalledTimes(2)
      expect(api.issuePrintCodes).toHaveBeenCalledExactlyOnceWith('7')
      const links = QRCode.toDataURL.mock.calls.map(([url]) => url)
      await dialog.findAll('button').find((button) => button.text() === 'Закрыть').trigger('click')
      expect(document.querySelector('.personal-qr-sheet')).toBeNull()
      await wrapper.findAll('button').find((button) => button.text() === 'Распечатать личные QR-коды').trigger('click')
      const reopened = openDialog()
      await reopened.findAll('button').find((button) => button.text() === 'Подготовить коды').trigger('click')
      await flushPromises()
      expect(api.issuePrintCodes).toHaveBeenCalledTimes(2)
      expect(QRCode.toDataURL.mock.calls.slice(4).map(([url]) => url)).toEqual(links)
    } finally {
      print.mockRestore()
      wrapper.unmount()
    }
    expect(document.querySelector('.personal-qr-sheet')).toBeNull()
  })

  it('удаляет завершённую попытку и выдачу только после подтверждения', async () => {
    const attempt = { id: 9, status: 'submitted', summary: {}, student: { person_id: 2, full_name: 'Участник' } }
    api.getAssignment.mockResolvedValueOnce({ ...assignment, attempts: [attempt] }).mockResolvedValueOnce(assignment)
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    await wrapper.get('button[title="Удалить попытку"]').trigger('click')
    let dialog = openDialog()
    expect(dialog.text()).toContain('Ответы и результат этой попытки будут удалены безвозвратно.')
    expect(api.deleteAttempt).not.toHaveBeenCalled()
    await dialog.findAll('button').find((button) => button.text() === 'Удалить попытку').trigger('click')
    await flushPromises()
    expect(api.deleteAttempt).toHaveBeenCalledWith(9)
    const menu = await openActions(wrapper)
    await menu.findAll('button').find((button) => button.text() === 'Удалить выдачу').trigger('click')
    dialog = openDialog()
    expect(api.deleteAssignment).not.toHaveBeenCalled()
    await dialog.findAll('button').find((button) => button.text() === 'Удалить выдачу').trigger('click')
    await flushPromises()
    expect(api.deleteAssignment).toHaveBeenCalledWith('7')
    expect(push).toHaveBeenCalledWith({ name: 'assignments' })
    wrapper.unmount()
  })

  it('для выдачи без класса показывает список сразу и добавляет несколько отмеченных', async () => {
    api.getAssignment.mockResolvedValueOnce({ ...assignment, class_id: null })
    api.addStudents.mockResolvedValueOnce({ ...assignment, class_id: null })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    expect(wrapper.text()).not.toContain('Привязать класс')
    await wrapper.findAll('button').find((button) => button.text() === 'Добавить участников').trigger('click')
    const dialog = openDialog()
    await flushPromises()
    expect(api.listParticipants).toHaveBeenCalledWith(expect.objectContaining({ assignment_id: 7, offset: 0, q: '' }), expect.any(AbortSignal))
    expect(dialog.get('button[type="submit"]').element.disabled).toBe(true)
    const checkboxes = dialog.findAll('input[type="checkbox"]')
    expect(checkboxes).toHaveLength(2)
    expect(dialog.get('[aria-live="polite"]').text()).toBe('Выбрано: 0')
    await checkboxes[0].setValue(true)
    expect(dialog.get('[aria-live="polite"]').text()).toBe('Выбрано: 1')
    await checkboxes[1].setValue(true)
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.addStudents).toHaveBeenCalledWith('7', { person_ids: [8, 9] })
    expect(wrapper.get('[role="status"]').text()).toBe('Добавлено участников: 2')
    wrapper.unmount()
  })
})

describe('список участников', () => {
  afterEach(() => vi.clearAllMocks())

  it('подгружает страницу при прокрутке и сбрасывает выдачу при выборе класса, сохраняя отметки', async () => {
    const page = (first) => Array.from({ length: 31 }, (_, index) => {
      const id = first + index
      return { person_id: id, full_name: `Участник ${id}` }
    })
    let finishOldPage
    api.listParticipants
      .mockResolvedValueOnce(page(1))
      .mockResolvedValueOnce(page(31))
      .mockImplementationOnce(() => new Promise((resolve) => { finishOldPage = resolve }))
      .mockResolvedValueOnce([{ person_id: 1, full_name: 'Участник 1', class_name: '5А' }])

    const wrapper = mount(AssignmentParticipantPicker)
    await flushPromises()
    const list = wrapper.get('[aria-label="Список участников"]')
    expect(list.findAll('input')).toHaveLength(30)
    Object.defineProperties(list.element, {
      clientHeight: { value: 240 },
      scrollHeight: { get: () => list.findAll('input').length * 40 },
    })
    await list.findAll('input')[0].setValue(true)
    list.element.scrollTop = 1000
    await list.trigger('scroll')
    await flushPromises()
    expect(api.listParticipants).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 30 }), expect.any(AbortSignal))
    expect(list.findAll('input')).toHaveLength(60)

    list.element.scrollTop = 2200
    await list.trigger('scroll')
    const oldSignal = api.listParticipants.mock.lastCall[1]
    await chooseOption(wrapper.get('[role="combobox"]'), '5А')
    await flushPromises()
    expect(oldSignal.aborted).toBe(true)
    expect(api.listParticipants).toHaveBeenLastCalledWith(expect.objectContaining({ class_id: 1, offset: 0 }), expect.any(AbortSignal))
    finishOldPage(page(61))
    await flushPromises()
    expect(list.findAll('input')).toHaveLength(1)
    expect(list.get('input').element.checked).toBe(true)
    expect(wrapper.get('[aria-live="polite"]').text()).toBe('Выбрано: 1')
    wrapper.unmount()
  })
})

describe('результат мотивации', () => {
  it('показывает уровень шкалы значком нужного цвета', () => {
    const data = { result: {}, student: {}, scales: [{ code: 'a', title: 'Шкала', value: 1, level: 'low', level_label: 'Низкий' }] }
    const badge = mount(MotivationResult, { props: { data } }).findAll('tbody span').find((span) => span.text() === 'Низкий')
    expect(badge.text()).toBe('Низкий')
    expect(badge.classes()).toContain('bg-amber-100')
  })
})
