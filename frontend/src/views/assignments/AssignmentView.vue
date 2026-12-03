<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  addStudents, deleteAssignment, deleteAttempt, exportUrl, getAssignment, recalculateAssignment, setAttemptBirthDate,
  syncAssignment, updateAssignment,
} from '@/api/diagnostic'
import { errorMessage, UiBadge, UiBreadcrumbs, UiButton, UiConfirm, UiCopyField, UiDialog, UiInput, UiTable } from 'sk-ui'
import AccessQrDialog from '@/components/AccessQrDialog.vue'
import AssignmentActionsMenu from '@/components/AssignmentActionsMenu.vue'
import AssignmentEditorsDialog from '@/components/AssignmentEditorsDialog.vue'
import AssignmentParticipantPicker from '@/components/AssignmentParticipantPicker.vue'
import PersonalQrDialog from '@/components/PersonalQrDialog.vue'
import PrintPersonalQrDialog from '@/components/PrintPersonalQrDialog.vue'
import { assignmentParticipants } from '@/utils/assignmentParticipants'
import { STATUS_TITLES, STATUS_TONES, formatDateTime } from '@/utils/format'

const props = defineProps({ id: { type: String, required: true } })

const assignment = ref(null)
const error = ref('')
const notice = ref('')
const busy = ref('')
const router = useRouter()
const removal = ref(null)
const deleting = ref(false)
const adding = ref(false)
const selected = ref([])
const addError = ref('')
const editingBirthDate = ref(null)
const birthDate = ref('')
const birthDateError = ref('')
const qrOpen = ref(false)
const editorsOpen = ref(false)
const personalQr = ref(null)
const personalQrOpen = ref(false)
const printQrOpen = ref(false)
const participantLabel = computed(() => assignment.value?.class_id ? 'Ученики' : 'Участники')
const publicUrl = computed(() => {
  const token = assignment.value?.public_token
  if (!token) return ''
  return new URL(router.resolve({ name: 'guest-attempt', params: { token } }).href, window.location.origin).href
})
const accessUrl = computed(() => publicUrl.value || new URL(router.resolve({ name: 'my' }).href, window.location.origin).href)
const assignmentOpen = computed(() => assignment.value?.is_active && (
  !assignment.value.closes_at || Date.parse(assignment.value.closes_at) > Date.now()
))
const canPrintQr = computed(() => assignmentOpen.value && assignment.value.attempts.some(
  (attempt) => attempt.student.person_id && attempt.status !== 'submitted',
))

const summaryLabels = computed(() => assignment.value?.summary_columns ?? [
  ...new Set(assignment.value?.attempts.flatMap((attempt) => Object.keys(attempt.summary))),
])
const columns = computed(() => [
  { key: 'student', label: assignment.value?.class_id ? 'Ученик' : 'Участник', primary: true },
  { key: 'status', label: 'Статус' },
  ...summaryLabels.value.map((label, index) => ({ key: `summary-${index}`, label })),
  { key: 'actions', label: 'Действия', mobileLabel: false },
])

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

const sync = () => act('sync', () => syncAssignment(props.id), ({ added }) =>
  added ? `Добавлено учеников: ${added}` : 'Новых учеников в классе нет')
const recalc = () => act('recalc', () => recalculateAssignment(props.id), 'Результаты пересчитаны')
const toggle = () =>
  act('toggle', () => updateAssignment(props.id, { is_active: !assignment.value.is_active }), assignment.value.is_active ? 'Выдача закрыта' : 'Выдача снова открыта')

function openPicker() {
  selected.value = []
  addError.value = ''
  adding.value = true
}

async function addParticipants() {
  if (!selected.value.length || busy.value) return
  busy.value = 'add'
  addError.value = ''
  error.value = ''
  notice.value = ''
  try {
    assignment.value = await addStudents(props.id, assignmentParticipants(selected.value))
    notice.value = `Добавлено участников: ${selected.value.length}`
    adding.value = false
  } catch (e) {
    addError.value = errorMessage(e)
  } finally {
    busy.value = ''
  }
}

async function remove() {
  const attempt = removal.value
  await act(
    'remove',
    async () => {
      await deleteAttempt(attempt.id)
      return getAssignment(props.id)
    },
    'Попытка удалена из выдачи',
  )
  removal.value = null
}

async function removeAssignment() {
  if (busy.value) return
  busy.value = 'delete'
  error.value = ''
  try {
    await deleteAssignment(props.id)
    await router.push({ name: 'assignments' })
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    deleting.value = false
    busy.value = ''
  }
}

function showPersonalQr(attempt) {
  personalQr.value = attempt
  personalQrOpen.value = true
}

function markQrIssued(ids) {
  const issued = new Set(ids)
  for (const attempt of assignment.value.attempts) {
    if (issued.has(attempt.id)) attempt.has_personal_access = true
  }
}

function editBirthDate(attempt) {
  editingBirthDate.value = attempt
  birthDate.value = attempt.student.birth_date || ''
  birthDateError.value = ''
}

async function saveBirthDate() {
  if (!editingBirthDate.value || !birthDate.value || busy.value) return
  busy.value = 'birth-date'
  birthDateError.value = ''
  notice.value = ''
  try {
    const attempt = editingBirthDate.value
    const { birth_date } = await setAttemptBirthDate(attempt.id, birthDate.value)
    attempt.student.birth_date = birth_date
    editingBirthDate.value = null
    notice.value = 'Дата рождения сохранена'
  } catch (e) {
    birthDateError.value = errorMessage(e)
  } finally {
    busy.value = ''
  }
}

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
            <UiBadge class="whitespace-nowrap">Завершили {{ assignment.submitted }}<template v-if="!assignment.guest_name_policy"> из {{ assignment.total }}</template></UiBadge>
            <UiBadge v-if="assignment.in_progress" tone="warning">В процессе {{ assignment.in_progress }}</UiBadge>
          </p>
        </div>
        <AssignmentActionsMenu
          :export-url="exportUrl(props.id)" :active="assignment.is_active" :busy="busy"
          @qr="qrOpen = true" @recalculate="recalc" @editors="editorsOpen = true" @toggle="toggle" @delete="deleting = true"
        />
      </div>

      <AccessQrDialog v-if="qrOpen" v-model:open="qrOpen" :url="accessUrl" />
      <AssignmentEditorsDialog
        v-if="editorsOpen" v-model:open="editorsOpen" :assignment-id="props.id"
        @saved="notice = 'Доступ к выдаче обновлён'"
      />
      <PersonalQrDialog
        v-if="personalQrOpen" v-model:open="personalQrOpen" :attempt="personalQr"
        :can-issue="!!assignmentOpen && personalQr.status !== 'submitted'"
        @access-changed="personalQr.has_personal_access = $event"
      />
      <PrintPersonalQrDialog
        v-if="printQrOpen" v-model:open="printQrOpen" :assignment-id="props.id" :assignment-title="assignment.title"
        @issued="markQrIssued"
      />

      <div class="mt-6 flex flex-wrap items-center justify-between gap-3">
        <h2 class="text-lg font-semibold">{{ participantLabel }}</h2>
        <UiCopyField v-if="publicUrl" :value="publicUrl" variant="link" label="Ссылка на диагностику" />
        <div v-else class="flex flex-wrap gap-2">
          <UiButton v-if="canPrintQr" :disabled="!!busy" @click="printQrOpen = true">Распечатать личные QR-коды</UiButton>
          <UiButton v-if="assignment.class_id" :disabled="!!busy" :loading="busy === 'sync'" @click="sync">
            Синхронизировать класс
          </UiButton>
          <UiButton :disabled="!!busy" @click="openPicker">Добавить участников</UiButton>
        </div>
      </div>

      <UiDialog v-model:open="adding" title="Добавить участников" :busy="busy === 'add'">
        <form class="grid gap-4" @submit.prevent="addParticipants">
          <AssignmentParticipantPicker v-model="selected" :assignment-id="assignment.id" :disabled="busy === 'add'" />
          <p v-if="addError" role="alert" class="text-sm text-red-700">{{ addError }}</p>
          <div class="flex flex-wrap items-center gap-2">
            <UiButton type="submit" variant="primary" :disabled="!selected.length" :loading="busy === 'add'">Добавить</UiButton>
            <UiButton variant="ghost" :disabled="busy === 'add'" @click="adding = false">Отмена</UiButton>
          </div>
        </form>
      </UiDialog>

      <UiDialog
        :open="!!editingBirthDate" title="Дата рождения" :busy="busy === 'birth-date'"
        @update:open="!$event && (editingBirthDate = null)"
      >
        <form v-if="editingBirthDate" class="grid gap-4" @submit.prevent="saveBirthDate">
          <p class="font-medium">{{ editingBirthDate.student.full_name }}</p>
          <UiInput v-model="birthDate" label="Дата рождения" type="date" required :disabled="!!busy" />
          <p v-if="birthDateError" role="alert" class="text-sm text-red-700">{{ birthDateError }}</p>
          <div class="flex flex-wrap gap-2">
            <UiButton type="submit" variant="primary" :disabled="!birthDate" :loading="busy === 'birth-date'">Сохранить</UiButton>
            <UiButton variant="ghost" :disabled="!!busy" @click="editingBirthDate = null">Отмена</UiButton>
          </div>
        </form>
      </UiDialog>

      <UiTable
        v-if="assignment.attempts.length || summaryLabels.length"
        class="assignment-table mt-3 md:overflow-x-auto!"
        role="region" aria-label="Таблица результатов" :tabindex="summaryLabels.length ? 0 : undefined"
        :label="`${participantLabel} в выдаче`" :columns="columns" :rows="assignment.attempts"
      >
        <template #cell-student="{ row: attempt }">
          <RouterLink v-if="attempt.status === 'submitted'" :to="{ name: 'attempt', params: { id: attempt.id } }" class="font-medium text-brand-700 hover:underline">
            {{ attempt.student.full_name }}
          </RouterLink>
          <span v-else>{{ attempt.student.full_name }}</span>
          <div v-if="!attempt.student.birth_date && assignment.needs_birth_date" class="mt-1 flex flex-wrap items-center gap-1 text-xs text-amber-700">
            <span>нет даты рождения</span>
            <UiButton
              size="sm" variant="ghost" class="size-7! px-0! text-ink-muted" :disabled="!!busy"
              :aria-label="`Изменить дату рождения: ${attempt.student.full_name}`" title="Изменить дату рождения"
              @click="editBirthDate(attempt)"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="size-4" aria-hidden="true">
                <path d="m14 5 5 5M4 20l5-1L20 8l-4-4L5 15z" />
              </svg>
            </UiButton>
          </div>
        </template>
        <template #cell-status="{ row: attempt }">
          <div class="w-max whitespace-nowrap">
            <UiBadge :tone="attempt.result_status === 'error' ? 'danger' : STATUS_TONES[attempt.status]">
              {{ attempt.result_status === 'error' ? 'Ошибка расчёта' : STATUS_TITLES[attempt.status] }}
            </UiBadge>
            <span v-if="attempt.submitted_at" class="mt-1 block text-xs text-ink-muted">{{ formatDateTime(attempt.submitted_at) }}</span>
          </div>
        </template>
        <template v-for="(label, index) in summaryLabels" :key="label" #[`cell-summary-${index}`]="{ row: attempt }">
          <div class="md:max-w-64">{{ attempt.summary[label] }}</div>
        </template>
        <template #cell-actions="{ row: attempt }">
          <div class="flex w-max gap-2">
            <UiButton
              v-if="attempt.student.person_id && (attempt.has_personal_access || (assignmentOpen && attempt.status !== 'submitted'))"
              size="sm" class="w-8 px-0!" :disabled="!!busy"
              :aria-label="`Личный QR-код: ${attempt.student.full_name}`" title="Личный QR-код" @click="showPersonalQr(attempt)"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" class="size-4" aria-hidden="true">
                <path d="M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h3v3h-3zm4 4h3v3h-3zm0-4h3m-7 7h2" />
              </svg>
            </UiButton>
            <UiButton
              size="sm" variant="danger-outline" class="w-8 px-0!" :disabled="!!busy"
              :aria-label="`Удалить попытку: ${attempt.student.full_name}`" title="Удалить попытку" @click="removal = attempt"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="size-4" aria-hidden="true">
                <path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5" />
              </svg>
            </UiButton>
          </div>
        </template>
      </UiTable>
      <p v-if="!assignment.attempts.length" class="mt-3 rounded-card border border-line bg-surface px-4 py-8 text-center text-ink-muted">В выдаче пока нет участников.</p>

      <UiConfirm
        :open="!!removal"
        title="Удалить попытку из выдачи?"
        confirm-label="Удалить попытку"
        variant="danger"
        :loading="busy === 'remove'"
        @update:open="removal = null"
        @confirm="remove"
      >
        <p>{{ removal?.student.full_name }}</p>
        <p v-if="removal?.status !== 'assigned'" class="mt-1">Ответы и результат этой попытки будут удалены безвозвратно.</p>
      </UiConfirm>
      <UiConfirm
        v-model:open="deleting" title="Удалить выдачу?" confirm-label="Удалить выдачу" variant="danger"
        :loading="busy === 'delete'" @confirm="removeAssignment"
      >
        <p>«{{ assignment.title }}»</p>
        <p class="mt-1">Все попытки, ответы и результаты этой выдачи будут удалены безвозвратно.</p>
      </UiConfirm>
    </template>
  </div>
</template>

<style scoped>
@media (min-width: 48rem) {
  .assignment-table :deep(th:first-child) {
    min-width: 11rem;
  }
  .assignment-table :deep(th:nth-child(n + 3):not(:last-child)) {
    min-width: 9rem;
  }
  .assignment-table :deep(:is(th, td):first-child) {
    position: sticky;
    inset-inline-start: 0;
  }
  .assignment-table :deep(:is(th, td):last-child) {
    position: sticky;
    inset-inline-end: 0;
  }
  .assignment-table :deep(th:is(:first-child, :last-child)) {
    background-color: var(--color-canvas);
  }
  .assignment-table :deep(td:is(:first-child, :last-child)) {
    background-color: var(--color-surface);
  }
}
</style>
