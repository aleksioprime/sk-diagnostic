import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import AnswerField from '@/components/questions/AnswerField.vue'
import { isColorQuestion } from '@/utils/colors'

const colors = ['blue', 'green', 'red', 'yellow', 'violet', 'brown', 'gray', 'black'].map((value, id) => ({ id, value }))

describe('isColorQuestion', () => {
  it('шкала из цветов методики — цветные плитки', () => {
    expect(isColorQuestion({ question_type: 'scale', scale_options: colors, options: [] })).toBe(true)
  })

  it('обычная шкала — подписи', () => {
    const scale = ['1', '2', '3', '4'].map((value, id) => ({ id, value }))
    expect(isColorQuestion({ question_type: 'scale', scale_options: scale, options: [] })).toBe(false)
  })

  it('расстановка цветов', () => {
    expect(isColorQuestion({ question_type: 'ranking', options: colors, scale_options: [] })).toBe(true)
  })
})

describe('показ выбранного порядка цветов', () => {
  it('скрывает список, сохраняет порядок выбора и позволяет сбросить ответ', async () => {
    const question = { question_type: 'ranking', options: colors, show_ranking_order: false }
    const field = mount(AnswerField, {
      props: { question, options: colors, scaleOptions: [], modelValue: { ranking: [1, 0] } },
    })

    expect(field.find('ol').exists()).toBe(false)
    expect(field.findAll('[aria-label="Выбрать цвет"]')).toHaveLength(6)
    await field.get('[aria-label="Выбрать цвет"]').trigger('click')
    expect(field.emitted('update:modelValue').at(-1)).toEqual([{ ranking: [1, 0, 2] }])

    await field.setProps({ modelValue: { ranking: colors.map(({ id }) => id) } })
    expect(field.get('[role="status"]').text()).toBe('Порядок полностью сформирован.')
    await field.findAll('button').find((item) => item.text() === 'Начать заново').trigger('click')
    expect(field.emitted('update:modelValue').at(-1)).toEqual([{ ranking: [] }])
    expect(field.findAll('[aria-label="Выбрать цвет"]')).toHaveLength(8)

    await field.setProps({ question: { ...question, show_ranking_order: true }, modelValue: { ranking: [1, 0] } })
    expect(field.findAll('ol li')).toHaveLength(2)
  })
})
