import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import * as api from '@/api/diagnostic'
import MotivationResult from '@/components/results/MotivationResult.vue'
import AssignmentListView from '@/views/assignments/AssignmentListView.vue'
import AssignmentView from '@/views/assignments/AssignmentView.vue'

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function () { this.open = true }
  HTMLDialogElement.prototype.close ??= function () { this.open = false }
})

const push = vi.fn()
vi.mock('vue-router', () => ({ RouterLink: { template: '<a><slot /></a>' }, useRoute: () => ({ query: {} }), useRouter: () => ({ push }) }))
vi.mock('@/api/diagnostic', () => ({
  listAssignments: vi.fn(async () => []),
  listTests: vi.fn(async () => []),
  listClasses: vi.fn(async () => [{ id: 1, name: '5А', students_count: 2 }]),
  createAssignment: vi.fn(async () => ({ id: 7 })),
  getAssignment: vi.fn(),
  syncAssignment: vi.fn(),
  addStudents: vi.fn(),
  searchParticipants: vi.fn(async () => [{ person_id: 8, full_name: 'Иванова Анна', class_name: '5А' }]),
  exportUrl: vi.fn(),
}))

async function openForm() {
  const wrapper = mount(AssignmentListView, { attachTo: document.body })
  await flushPromises()
  await wrapper.findAll('button').find((b) => b.text() === 'Создать выдачу').trigger('click')
  return { wrapper, dialog: openDialog() }
}

const openDialog = () => new DOMWrapper(document.querySelector('dialog[open]'))

async function chooseParticipant(dialog) {
  await dialog.get('input[type="search"]').setValue('Иванова Анна')
  const match = () => dialog.findAll('button').find((button) => button.text().includes('Иванова Анна'))
  await vi.waitFor(() => expect(match()).toBeDefined())
  await match().trigger('click')
}

describe('выдача методики', () => {
  afterEach(() => vi.clearAllMocks())

  it('без методики не отправляет форму и показывает ошибку', async () => {
    const { wrapper, dialog } = await openForm()
    await dialog.get('form').trigger('submit')
    expect(api.createAssignment).not.toHaveBeenCalled()
    expect(dialog.get('[role="alert"]').text()).toBe('Выберите методику')
    wrapper.unmount()
  })

  it('отправляет выбранные методику и класс', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await dialog.findAll('select')[1].setValue('1')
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
    expect(api.searchParticipants).toHaveBeenCalledWith('Иванова Анна')
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, person_ids: [8], title: '' })
    wrapper.unmount()
  })

  it('создаёт выдачу по ссылке с необязательным ФИО', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const { wrapper, dialog } = await openForm()
    await dialog.get('[value="guest"]').setValue(true)
    await dialog.findAll('select')[1].setValue('optional')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, guest_name_policy: 'optional', title: '' })
    wrapper.unmount()
  })
})

describe('состав класса в выдаче', () => {
  afterEach(() => vi.clearAllMocks())

  const assignment = { title: 'Выдача', class_id: 1, is_active: true, attempts: [], total: 0, submitted: 0 }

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

  it('для выдачи без класса открывает добавление участников в диалоге', async () => {
    api.getAssignment.mockResolvedValueOnce({ ...assignment, class_id: null })
    api.addStudents.mockResolvedValueOnce({ ...assignment, class_id: null })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    expect(wrapper.text()).not.toContain('Привязать класс')
    await wrapper.findAll('button').find((button) => button.text() === 'Добавить участников').trigger('click')
    const dialog = openDialog()
    expect(dialog.get('button[type="submit"]').element.disabled).toBe(true)
    await chooseParticipant(dialog)
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(api.addStudents).toHaveBeenCalledWith('7', [8])
    expect(wrapper.get('[role="status"]').text()).toBe('Добавлено участников: 1')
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
