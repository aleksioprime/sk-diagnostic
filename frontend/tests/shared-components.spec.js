import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/api/diagnostic'
import MotivationResult from '@/components/results/MotivationResult.vue'
import AssignmentListView from '@/views/assignments/AssignmentListView.vue'
import AssignmentView from '@/views/assignments/AssignmentView.vue'

const push = vi.fn()
vi.mock('vue-router', () => ({ RouterLink: { template: '<a><slot /></a>' }, useRoute: () => ({ query: {} }), useRouter: () => ({ push }) }))
vi.mock('@/api/diagnostic', () => ({
  listAssignments: vi.fn(async () => []),
  listTests: vi.fn(async () => []),
  listClasses: vi.fn(async () => [{ id: 1, name: '5А', students_count: 2 }]),
  createAssignment: vi.fn(async () => ({ id: 7 })),
  getAssignment: vi.fn(),
  syncAssignment: vi.fn(),
  exportUrl: vi.fn(),
}))

async function openForm() {
  const wrapper = mount(AssignmentListView, { attachTo: document.body })
  await flushPromises()
  await wrapper.findAll('button').find((b) => b.text() === 'Выдать классу').trigger('click')
  return wrapper
}

describe('выдача методики', () => {
  afterEach(() => vi.clearAllMocks())

  it('без методики не отправляет форму и показывает ошибку', async () => {
    const wrapper = await openForm()
    await wrapper.get('form').trigger('submit')
    expect(api.createAssignment).not.toHaveBeenCalled()
    expect(wrapper.get('[role="alert"]').text()).toBe('Выберите методику и класс')
    expect(wrapper.findAll('[role="combobox"]')[0].attributes('aria-invalid')).toBe('true')
    wrapper.unmount()
  })

  it('отправляет выбранные методику и класс', async () => {
    api.listTests.mockResolvedValueOnce([{ id: 3, title: 'Мотивация' }])
    const wrapper = await openForm()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(api.createAssignment).toHaveBeenCalledWith({ test_id: 3, class_id: 1, title: '' })
    expect(push).toHaveBeenCalledWith({ name: 'assignment', params: { id: 7 } })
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
    expect(api.syncAssignment).toHaveBeenCalledWith('7', undefined)
    expect(wrapper.get('[role="status"]').text()).toBe('Добавлено учеников: 1')
    expect(wrapper.get('table').text()).toContain('Новый ученик')
    wrapper.unmount()
  })

  it('предлагает выбрать класс для перенесённой выдачи', async () => {
    api.getAssignment.mockResolvedValueOnce({ ...assignment, class_id: null })
    api.syncAssignment.mockResolvedValueOnce({ ...assignment, added: 0 })
    const wrapper = mount(AssignmentView, { props: { id: '7' }, attachTo: document.body })
    await flushPromises()
    await wrapper.findAll('button').find((button) => button.text() === 'Привязать класс').trigger('click')
    await flushPromises()
    expect(wrapper.get('button[type="submit"]').element.disabled).toBe(true)
    await wrapper.get('[aria-label="Класс выдачи"]').trigger('click')
    const selectedClass = [...document.querySelectorAll('[role="option"]')].find((item) => item.textContent.trim() === '5А')
    selectedClass.click()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(api.syncAssignment).toHaveBeenCalledWith('7', 1)
    expect(wrapper.get('[role="status"]').text()).toBe('Класс привязан. Новых учеников в классе нет')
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
