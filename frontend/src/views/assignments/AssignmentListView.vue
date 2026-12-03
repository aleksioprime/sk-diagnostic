<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { createAssignment, listAssignments, listClasses, listTests } from '@/api/diagnostic'
import { errorMessage, SkeletonTable, UiBadge, UiButton, UiDialog, UiInput, UiSelect, useUrlQuery } from 'sk-ui'
import AssignmentParticipantPicker from '@/components/AssignmentParticipantPicker.vue'
import { assignmentParticipants } from '@/utils/assignmentParticipants'
import { formatDate } from '@/utils/format'

const router = useRouter()
const assignments = ref([])
const tests = ref([])
const classes = ref([])
const loading = ref(true)
const error = ref('')
const formOpen = ref(false)
const form = ref({})
const selected = ref([])
const formError = ref('')
const saving = ref(false)
const modes = [
  { value: 'class', label: 'Весь класс' },
  { value: 'people', label: 'Выбранные люди' },
  { value: 'guest', label: 'По ссылке без входа' },
]
const test = computed(() => tests.value.find((item) => item.id === form.value.test_id))
const { route, setQuery } = useUrlQuery()
const filter = computed({
  get: () => route.query.status === 'closed' ? route.query.status : 'active',
  set: (value) => setQuery({ status: value === 'active' ? undefined : value }),
})

const shown = computed(() => assignments.value.filter((a) => (filter.value === 'active' ? a.is_active : !a.is_active)))

onMounted(async () => {
  try {
    ;[assignments.value, tests.value, classes.value] = await Promise.all([listAssignments(), listTests(), listClasses()])
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
})

function openForm() {
  form.value = { test_id: tests.value[0]?.id ?? null, class_id: null, title: '', mode: 'class', guest_name_policy: 'hidden' }
  selected.value = []
  formError.value = ''
  formOpen.value = true
}

async function create() {
  if (saving.value) return
  formError.value = ''
  const { test_id, class_id, title, mode, guest_name_policy } = form.value
  if (!test_id || (mode === 'class' && !class_id) || (mode === 'people' && !selected.value.length)) {
    formError.value = !test_id ? 'Выберите методику' : mode === 'class' ? 'Выберите класс' : 'Выберите участников'
    return
  }
  const recipients = mode === 'class' ? { class_id } : mode === 'people' ? assignmentParticipants(selected.value) : { guest_name_policy }
  saving.value = true
  try {
    const assignment = await createAssignment({ test_id, title, ...recipients })
    formOpen.value = false
    await router.push({ name: 'assignment', params: { id: assignment.id } })
  } catch (e) {
    formError.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-2xl font-bold">Диагностики</h1>
      <UiButton variant="primary" :disabled="loading" @click="openForm">Создать выдачу</UiButton>
    </div>

    <UiDialog v-model:open="formOpen" title="Создать выдачу" :busy="saving">
      <form class="grid gap-4" @submit.prevent="create">
        <fieldset :disabled="saving" class="grid min-w-0 gap-4">
          <div class="grid min-w-0 gap-1.5 text-sm">
            <span id="assignment-method-label" class="font-medium">Методика</span>
            <UiSelect
              v-model="form.test_id" :disabled="saving" :invalid="formError === 'Выберите методику'"
              aria-labelledby="assignment-method-label" aria-required="true" class="w-full" autofocus
              @update:model-value="formError = ''"
            >
              <option :value="null" disabled>Выберите методику</option>
              <option v-for="item in tests" :key="item.id" :value="item.id">{{ item.title }}</option>
            </UiSelect>
          </div>
          <UiInput v-model="form.title" label="Название (необязательно)" maxlength="500" />
          <fieldset class="grid gap-2 text-sm">
            <legend class="pb-2 font-medium">Кому выдать</legend>
            <label v-for="mode in modes" :key="mode.value" class="flex items-center gap-2">
              <input v-model="form.mode" type="radio" name="assignment-mode" :value="mode.value" class="size-4 accent-brand-600" @change="formError = ''" />
              {{ mode.label }}
            </label>
          </fieldset>
          <div v-if="form.mode === 'class'" class="grid min-w-0 gap-1.5 text-sm">
            <span id="assignment-class-label" class="font-medium">Класс</span>
            <UiSelect
              v-model="form.class_id" :disabled="saving" :invalid="formError === 'Выберите класс'"
              aria-labelledby="assignment-class-label" aria-required="true" class="w-full"
              @update:model-value="formError = ''"
            >
              <option :value="null" disabled>Выберите класс</option>
              <option v-for="item in classes" :key="item.id" :value="item.id">{{ item.name }} ({{ item.students_count }} уч.)</option>
            </UiSelect>
          </div>
          <AssignmentParticipantPicker v-else-if="form.mode === 'people'" v-model="selected" :disabled="saving" />
          <div v-else class="grid min-w-0 gap-1.5 text-sm">
            <span id="assignment-name-policy-label" class="font-medium">ФИО при прохождении</span>
            <UiSelect v-model="form.guest_name_policy" :disabled="saving" aria-labelledby="assignment-name-policy-label" class="w-full">
              <option value="hidden">Не запрашивать</option>
              <option value="optional">По желанию</option>
              <option value="required">Обязательно</option>
            </UiSelect>
          </div>
        </fieldset>
        <p v-if="test?.needs_birth_date" class="text-sm text-ink-muted">Для этой методики нужна дата рождения участника.</p>
        <p v-if="formError" role="alert" class="text-sm text-red-700">{{ formError }}</p>
        <div class="flex flex-wrap gap-2">
          <UiButton type="submit" variant="primary" :loading="saving">Создать</UiButton>
          <UiButton variant="ghost" :disabled="saving" @click="formOpen = false">Отмена</UiButton>
        </div>
      </form>
    </UiDialog>

    <p v-if="error" role="alert" class="mt-4 rounded-control bg-red-100 px-3 py-2 text-sm text-red-800">{{ error }}</p>

    <div class="mt-6 flex gap-1 text-sm" role="tablist">
      <button
        v-for="(label, key) in { active: 'Идут', closed: 'Закрытые' }"
        :key="key"
        type="button"
        role="tab"
        :aria-selected="filter === key"
        class="rounded-control px-3 py-1.5"
        :class="filter === key ? 'bg-brand-100 font-medium text-brand-700' : 'text-ink-muted hover:bg-brand-50'"
        @click="filter = key"
      >
        {{ label }}
      </button>
    </div>

    <SkeletonTable v-if="loading" class="mt-4" :rows="4" />
    <p v-else-if="!shown.length" class="mt-10 text-center text-ink-muted">Здесь пока пусто.</p>
    <ul v-else class="mt-4 grid gap-3">
      <li v-for="a in shown" :key="a.id">
        <RouterLink
          :to="{ name: 'assignment', params: { id: a.id } }"
          class="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-card border border-line bg-surface p-4 hover:border-brand-200"
        >
          <div class="min-w-0 flex-1">
            <p class="font-semibold">{{ a.title }}</p>
            <p class="mt-1 text-sm text-ink-muted">{{ a.test_title }} · {{ formatDate(a.created_at) }}</p>
          </div>
          <div class="flex flex-wrap gap-2">
            <UiBadge tone="success">Завершили {{ a.submitted }}<template v-if="!a.guest_name_policy"> из {{ a.total }}</template></UiBadge>
            <UiBadge v-if="a.in_progress" tone="warning">В процессе {{ a.in_progress }}</UiBadge>
          </div>
        </RouterLink>
      </li>
    </ul>
  </div>
</template>
