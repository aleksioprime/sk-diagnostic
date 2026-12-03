<script setup>
import { computed, onMounted, ref, useId, watch } from 'vue'
import { errorMessage, UiButton, UiDisclosure, UiDisclosureButton, UiDisclosurePanel, UiInput, UiScrollList, UiSelect } from 'sk-ui'
import { listClasses, listParticipants } from '@/api/diagnostic'
import NewAssignmentParticipantDialog from '@/components/NewAssignmentParticipantDialog.vue'

const props = defineProps({
  assignmentId: { type: Number, default: null },
  disabled: { type: Boolean, default: false },
})
const selected = defineModel({ type: Array, default: () => [] })
const PAGE_SIZE = 30
const classSelectId = useId()
const query = ref('')
const classId = ref(null)
const classes = ref([])
const loadingClasses = ref(false)
const classError = ref('')
const scroller = ref(null)
const matches = ref([])
const loading = ref(false)
const error = ref('')
const hasMore = ref(true)
const selectedIds = computed(() => new Set(selected.value.filter((person) => person.person_id).map((person) => person.person_id)))
const limitReached = computed(() => selected.value.length >= 100)
const selectedOpen = ref(false)
const newOpen = ref(false)

let activeRequest

async function loadClasses() {
  loadingClasses.value = true
  classError.value = ''
  try {
    classes.value = await listClasses()
  } catch (e) {
    classError.value = errorMessage(e)
  } finally {
    loadingClasses.value = false
  }
}

onMounted(loadClasses)

watch(
  [() => query.value.trim(), classId, () => props.assignmentId],
  ([q, class_id, assignment_id], previous, onCleanup) => {
    const controller = new AbortController()
    const request = { filters: { q, class_id, assignment_id }, offset: 0, pending: false, signal: controller.signal }
    activeRequest = request
    matches.value = []
    error.value = ''
    hasMore.value = true
    loading.value = true
    scroller.value?.scrollToTop()

    const typing = previous.length && q !== previous[0] && class_id === previous[1] && assignment_id === previous[2]
    const timer = typing ? setTimeout(() => loadPage(request), 250) : null
    onCleanup(() => {
      controller.abort()
      clearTimeout(timer)
    })
    if (timer === null) loadPage(request)
  },
  { immediate: true },
)

async function loadPage(request = activeRequest) {
  if (request.pending || request.signal.aborted || !hasMore.value) return
  request.pending = true
  loading.value = true
  error.value = ''
  try {
    const results = await listParticipants({
      ...request.filters, offset: request.offset, limit: PAGE_SIZE + 1,
    }, request.signal)
    if (request.signal.aborted) return
    const page = results.slice(0, PAGE_SIZE)
    const seen = new Set(matches.value.map((person) => person.person_id))
    matches.value = [...matches.value, ...page.filter((person) => !seen.has(person.person_id))]
    request.offset += page.length
    hasMore.value = results.length > PAGE_SIZE
  } catch (e) {
    if (!request.signal.aborted) error.value = errorMessage(e)
  } finally {
    request.pending = false
    if (!request.signal.aborted) loading.value = false
  }
}

function toggle(person, checked) {
  if (!checked) remove(person.person_id)
  else if (!limitReached.value && !selectedIds.value.has(person.person_id)) selected.value = [...selected.value, person]
}

function remove(id) {
  selected.value = selected.value.filter((person) => (person.person_id ?? person.registration_id) !== id)
  if (!selected.value.length) selectedOpen.value = false
}

function chooseParticipant(person) {
  if (limitReached.value) return
  if (person.registration_id) selected.value = [...selected.value, person]
  else toggle(person, true)
}
</script>

<template>
  <div class="grid min-w-0 gap-2">
    <div class="grid gap-3 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <UiInput
        v-model="query" type="search" label="Поиск по ФИО" maxlength="100" placeholder="Например, Иванова Анна"
        :disabled="disabled" autofocus @keydown.enter.prevent
      />
      <div class="grid min-w-0 gap-1.5">
        <label :id="`${classSelectId}-label`" :for="classSelectId" class="text-sm font-medium">Класс</label>
        <UiSelect
          :id="classSelectId" v-model="classId" :disabled="disabled || loadingClasses"
          :aria-labelledby="`${classSelectId}-label`" class="w-full"
        >
          <option :value="null">{{ loadingClasses ? 'Загрузка…' : 'Все участники' }}</option>
          <option v-for="item in classes" :key="item.id" :value="item.id">{{ item.name }}</option>
        </UiSelect>
      </div>
    </div>
    <p v-if="classError" class="flex flex-wrap items-center gap-2 text-sm text-red-700">
      <span role="alert">Не удалось загрузить классы. {{ classError }}</span>
      <UiButton size="sm" :disabled="disabled" @click="loadClasses">Повторить</UiButton>
    </p>
    <UiScrollList
      ref="scroller" label="Список участников" :loading="loading" :has-more="hasMore && !error && !disabled"
      class="h-[min(15rem,45dvh)] sm:h-[min(18rem,45dvh)]" @load-more="loadPage()"
    >
      <ul v-if="matches.length" class="divide-y divide-line">
        <li v-for="person in matches" :key="person.person_id">
          <label class="flex gap-3 px-3 py-2 text-sm" :class="selectedIds.has(person.person_id) ? 'bg-brand-50' : 'hover:bg-brand-50'">
            <input
              type="checkbox" class="mt-0.5"
              :checked="selectedIds.has(person.person_id)"
              :disabled="disabled || (limitReached && !selectedIds.has(person.person_id))"
              @change="toggle(person, $event.target.checked)"
            />
            <span class="min-w-0 wrap-anywhere">
              <span class="block font-medium">{{ person.full_name || 'Без имени' }}</span>
              <span v-if="person.class_name || person.email" class="block text-xs text-ink-muted">{{ [person.class_name, person.email].filter(Boolean).join(' · ') }}</span>
            </span>
          </label>
        </li>
      </ul>
      <p v-if="loading" role="status" class="px-3 py-2 text-sm text-ink-muted">Загружаем участников…</p>
      <div v-else-if="error" class="flex flex-wrap items-center gap-2 px-3 py-2 text-sm text-red-700">
        <span role="alert">{{ error }}</span>
        <UiButton size="sm" :disabled="disabled" @click="loadPage()">Повторить</UiButton>
      </div>
      <p v-else-if="!matches.length" class="px-3 py-2 text-sm text-ink-muted">Подходящих участников нет.</p>
    </UiScrollList>
    <div class="flex flex-wrap items-start justify-between gap-2">
      <UiDisclosure v-model:open="selectedOpen">
        <UiDisclosureButton :disabled="!selected.length">
          <span aria-live="polite">Выбрано: {{ selected.length }}</span>
        </UiDisclosureButton>
        <UiDisclosurePanel>
          <ul v-if="selected.length" class="max-h-28 divide-y divide-line overflow-y-auto rounded-control border border-line text-sm">
            <li v-for="person in selected" :key="person.person_id ?? person.registration_id" class="flex min-w-0 items-center justify-between gap-2 px-2">
              <span class="min-w-0 wrap-anywhere">
                {{ person.full_name || 'Без имени' }}
                <span v-if="person.registration_id" class="text-xs text-ink-muted">Новая персона</span>
              </span>
              <UiButton size="sm" variant="ghost" class="shrink-0 px-2!" :disabled="disabled" :aria-label="`Убрать ${person.full_name} из выбранных`" @click="remove(person.person_id ?? person.registration_id)">×</UiButton>
            </li>
          </ul>
        </UiDisclosurePanel>
      </UiDisclosure>
      <UiButton size="sm" :disabled="disabled || limitReached" @click="newOpen = true">Новая персона</UiButton>
    </div>
    <NewAssignmentParticipantDialog
      v-if="newOpen"
      v-model:open="newOpen"
      :assignment-id="assignmentId"
      :initial-name="query"
      :selected-ids="selectedIds"
      @select="chooseParticipant"
    />
    <p v-if="limitReached" role="status" class="text-sm text-ink-muted">За один раз можно выбрать до 100 участников.</p>
  </div>
</template>
