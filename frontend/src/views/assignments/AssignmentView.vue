<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  addStudents, deleteAttempt, exportUrl, getAssignment, listClasses, recalculateAssignment,
  searchStudents, syncAssignment, updateAssignment,
} from '@/api/diagnostic'
import { errorMessage, UiBadge, UiBreadcrumbs, UiButton, UiCard, UiConfirm, UiInput, UiSelect, UiTable } from 'sk-ui'
import { STATUS_TITLES, STATUS_TONES, formatDateTime } from '@/utils/format'

const props = defineProps({ id: { type: String, required: true } })

const assignment = ref(null)
const error = ref('')
const notice = ref('')
const busy = ref('')
const query = ref('')
const matches = ref([])
const removal = ref(null) // попытка ученика, которую подтверждают
const classes = ref(null)
const classId = ref(null)
const loadingClasses = ref(false)

// Колонки сводки: первые показатели результата (уровень, ВК и т. п.)
const summaryLabels = computed(() => {
  const keys = new Set(assignment.value?.attempts.flatMap((attempt) => Object.keys(attempt.summary)))
  return [...keys].slice(0, 4)
})
const columns = computed(() => [
  { key: 'student', label: 'Ученик', primary: true },
  { key: 'status', label: 'Статус' },
  ...summaryLabels.value.map((label, index) => ({ key: `summary-${index}`, label })),
  { key: 'actions', label: 'Действия', mobileLabel: false },
])
const found = computed(() => {
  const enrolled = new Set(assignment.value?.attempts.map((attempt) => attempt.student.person_id))
  return matches.value.filter((person) => !enrolled.has(person.person_id))
})

onMounted(load)

async function load() {
  try {
    assignment.value = await getAssignment(props.id)
  } catch (e) {
    error.value = errorMessage(e)
  }
}

async function act(name, action, success) {
  if (busy.value) return
  busy.value = name
  error.value = ''
  notice.value = ''
  try {
    assignment.value = await action()
    notice.value = typeof success === 'function' ? success(assignment.value) : success
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = ''
  }
}

async function showClassOptions() {
  loadingClasses.value = true
  error.value = ''
  try {
    classes.value = await listClasses()
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loadingClasses.value = false
  }
}

function sync() {
  const selectedClass = assignment.value.class_id ? undefined : classId.value
  if (!assignment.value.class_id && !selectedClass) return
  return act('sync', () => syncAssignment(props.id, selectedClass), ({ added }) => {
    const result = added ? `Добавлено учеников: ${added}` : 'Новых учеников в классе нет'
    return selectedClass ? `Класс привязан. ${result}` : result
  })
}
const recalc = () => act('recalc', () => recalculateAssignment(props.id), 'Результаты пересчитаны')
const toggle = () =>
  act('toggle', () => updateAssignment(props.id, { is_active: !assignment.value.is_active }), assignment.value.is_active ? 'Выдача закрыта' : 'Выдача снова открыта')

async function addStudent(person) {
  query.value = ''
  matches.value = []
  await act('add', () => addStudents(props.id, [person.person_id]), `${person.full_name} добавлен(а)`)
}

async function remove() {
  const attempt = removal.value
  await act(
    'remove',
    async () => {
      await deleteAttempt(attempt.id)
      return getAssignment(props.id)
    },
    'Ученик убран',
  )
  removal.value = null
}

watch(query, (value, _, onCleanup) => {
  matches.value = []
  if (value.trim().length < 2) return
  let cancelled = false
  const timer = setTimeout(async () => {
    try {
      const results = await searchStudents(value.trim())
      if (!cancelled) matches.value = results
    } catch {
      if (!cancelled) matches.value = []
    }
  }, 300)
  onCleanup(() => {
    cancelled = true
    clearTimeout(timer)
  })
})
</script>

<template>
  <div>
    <UiBreadcrumbs
      :items="[
        { label: 'Диагностики', to: { name: 'assignments' } },
        { label: 'Назначение' },
      ]"
    />
    <p v-if="error" role="alert" class="mt-4 rounded-control bg-red-100 px-3 py-2 text-sm text-red-800">{{ error }}</p>
    <p v-if="notice" role="status" class="mt-4 rounded-control bg-brand-50 px-3 py-2 text-sm text-brand-700">{{ notice }}</p>

    <template v-if="assignment">
      <div class="mt-2 flex flex-wrap items-start gap-4">
        <!-- Базовая ширина: на узком экране кнопки переносятся под заголовок, а не сжимают его -->
        <div class="min-w-0 flex-1 basis-80">
          <p class="text-sm text-ink-muted">{{ assignment.test_title }}<template v-if="assignment.class_name"> · {{ assignment.class_name }}</template></p>
          <h1 class="text-2xl font-bold">{{ assignment.title }}</h1>
          <p class="mt-2 flex flex-wrap gap-2">
            <UiBadge :tone="assignment.is_active ? 'success' : 'neutral'">{{ assignment.is_active ? 'Идёт' : 'Закрыта' }}</UiBadge>
            <UiBadge>Завершили {{ assignment.submitted }} из {{ assignment.total }}</UiBadge>
            <UiBadge v-if="assignment.in_progress" tone="warning">В процессе {{ assignment.in_progress }}</UiBadge>
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <a :href="exportUrl(props.id)" class="inline-flex h-10 items-center rounded-control bg-brand-600 px-4 font-medium text-white hover:bg-brand-700">Скачать Excel</a>
          <UiButton :disabled="!!busy" :loading="busy === 'recalc'" @click="recalc">Пересчитать</UiButton>
          <UiButton variant="ghost" :disabled="!!busy" :loading="busy === 'toggle'" @click="toggle">{{ assignment.is_active ? 'Закрыть' : 'Открыть снова' }}</UiButton>
        </div>
      </div>

      <div class="mt-6 flex flex-wrap items-center justify-between gap-3">
        <h2 class="text-lg font-semibold">Ученики</h2>
        <UiButton v-if="assignment.class_id" :disabled="!!busy" :loading="busy === 'sync'" @click="sync">
          Синхронизировать класс
        </UiButton>
        <UiButton v-else-if="classes === null" :disabled="!!busy" :loading="loadingClasses" @click="showClassOptions">
          Привязать класс
        </UiButton>
      </div>

      <UiCard v-if="!assignment.class_id && classes !== null" class="mt-3">
        <form v-if="classes.length" class="grid gap-3" @submit.prevent="sync">
          <p class="text-sm text-ink-muted">Выберите класс этой выдачи. Ученики из актуального состава класса получат диагностику, а имеющиеся попытки сохранятся.</p>
          <div class="flex flex-wrap items-center gap-2">
            <UiSelect v-model="classId" aria-label="Класс выдачи" :disabled="!!busy">
              <option :value="null">Выберите класс</option>
              <option v-for="item in classes" :key="item.id" :value="item.id">{{ item.name }}</option>
            </UiSelect>
            <UiButton type="submit" variant="primary" :disabled="!classId || !!busy" :loading="busy === 'sync'">Привязать и синхронизировать</UiButton>
            <UiButton variant="ghost" :disabled="!!busy" @click="(classes = null), (classId = null)">Отмена</UiButton>
          </div>
        </form>
        <p v-else class="text-sm text-ink-muted">В справочнике нет классов текущего учебного года.</p>
      </UiCard>

      <UiTable v-if="assignment.attempts.length" class="mt-3" label="Ученики в выдаче" :columns="columns" :rows="assignment.attempts">
        <template #cell-student="{ row: attempt }">
          <RouterLink v-if="attempt.status === 'submitted'" :to="{ name: 'attempt', params: { id: attempt.id } }" class="font-medium text-brand-700 hover:underline">
            {{ attempt.student.full_name }}
          </RouterLink>
          <span v-else>{{ attempt.student.full_name }}</span>
          <span v-if="!attempt.student.birth_date && assignment.needs_birth_date" class="block text-xs text-amber-700">нет даты рождения</span>
        </template>
        <template #cell-status="{ row: attempt }">
          <UiBadge :tone="attempt.result_status === 'error' ? 'danger' : STATUS_TONES[attempt.status]">
            {{ attempt.result_status === 'error' ? 'Ошибка расчёта' : STATUS_TITLES[attempt.status] }}
          </UiBadge>
          <span v-if="attempt.submitted_at" class="mt-1 block text-xs text-ink-muted">{{ formatDateTime(attempt.submitted_at) }}</span>
        </template>
        <template v-for="(label, index) in summaryLabels" :key="label" #[`cell-summary-${index}`]="{ row: attempt }">
          {{ attempt.summary[label] }}
        </template>
        <template #cell-actions="{ row: attempt }">
          <UiButton v-if="attempt.status === 'assigned'" size="sm" variant="danger-outline" :disabled="!!busy" @click="removal = attempt">Убрать</UiButton>
        </template>
      </UiTable>
      <p v-else class="mt-3 rounded-card border border-line bg-surface px-4 py-8 text-center text-ink-muted">В выдаче пока нет учеников.</p>

      <div class="relative mt-6 max-w-md">
        <UiInput v-model="query" label="Добавить ученика" type="search" placeholder="Фамилия ученика" :disabled="!!busy" />
        <ul v-if="found.length" class="absolute inset-x-0 z-10 mt-1 max-h-64 overflow-auto rounded-control border border-line bg-surface shadow-lg">
          <li v-for="person in found" :key="person.person_id">
            <button type="button" class="w-full px-3 py-2 text-left hover:bg-brand-50" :disabled="!!busy" @click="addStudent(person)">
              {{ person.full_name }} <span class="text-xs text-ink-muted">{{ person.class_name }}</span>
            </button>
          </li>
        </ul>
      </div>

      <UiConfirm
        :open="!!removal"
        title="Убрать ученика из выдачи?"
        confirm-label="Убрать"
        variant="danger"
        :loading="busy === 'remove'"
        @update:open="removal = null"
        @confirm="remove"
      >
        {{ removal?.student.full_name }}
      </UiConfirm>
    </template>
  </div>
</template>
