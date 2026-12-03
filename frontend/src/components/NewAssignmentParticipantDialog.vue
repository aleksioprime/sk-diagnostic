<script setup>
import { computed, ref, watch } from 'vue'
import { errorMessage, UiButton, UiDialog, UiInput, UiScrollList } from 'sk-ui'
import { suggestParticipants } from '@/api/diagnostic'

const props = defineProps({
  assignmentId: { type: Number, default: null },
  initialName: { type: String, default: '' },
  selectedIds: { type: Set, required: true },
})
const open = defineModel('open', { type: Boolean, default: false })
const emit = defineEmits(['select'])
const name = ref(props.initialName)
const normalized = computed(() => name.value.trim().replace(/\s+/g, ' '))
const valid = computed(() => {
  const [last, first, ...middle] = normalized.value.split(' ')
  return !!last && !!first && [last, first, middle.join(' ')].every((part) => part.length <= 100)
})
const suggestions = ref([])
const loading = ref(false)
const error = ref('')

watch(normalized, (q, _, onCleanup) => {
  suggestions.value = []
  error.value = ''
  loading.value = valid.value
  if (!valid.value) return
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const results = await suggestParticipants({ q, assignment_id: props.assignmentId }, controller.signal)
      if (!controller.signal.aborted) suggestions.value = results
    } catch (e) {
      if (!controller.signal.aborted) error.value = errorMessage(e)
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, 250)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
}, { immediate: true })

function choose(person) {
  emit('select', person)
  open.value = false
}

function create() {
  if (!valid.value || loading.value) return
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  const registration_id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  choose({ registration_id, full_name: normalized.value })
}
</script>

<template>
  <UiDialog v-model:open="open" title="Новая персона">
    <form class="grid gap-3" @submit.prevent.stop="create">
      <UiInput v-model="name" label="Фамилия, имя и отчество" maxlength="250" autofocus />
      <UiScrollList label="Похожие записи" :loading="loading" class="h-[min(11rem,35dvh)]">
        <p v-if="!valid" class="px-3 py-2 text-sm text-ink-muted">Введите фамилию и имя, чтобы найти похожие записи.</p>
        <p v-else-if="loading" role="status" class="px-3 py-2 text-sm text-ink-muted">Ищем похожие записи…</p>
        <p v-else-if="error" role="alert" class="px-3 py-2 text-sm text-red-700">{{ error }}</p>
        <p v-else-if="!suggestions.length" class="px-3 py-2 text-sm text-ink-muted">Похожих записей нет.</p>
        <ul v-else class="divide-y divide-line">
          <li v-for="person in suggestions" :key="person.person_id" class="flex items-center justify-between gap-2 px-3 py-2 text-sm">
            <div class="min-w-0 wrap-anywhere">
              <span class="block font-medium">{{ person.full_name }}</span>
              <span v-if="person.class_name || person.email" class="block text-xs text-ink-muted">
                {{ [person.class_name, person.email].filter(Boolean).join(' · ') }}
              </span>
            </div>
            <span v-if="person.enrolled || selectedIds.has(person.person_id)" class="shrink-0 text-xs text-ink-muted">
              {{ person.enrolled ? 'Уже в выдаче' : 'Выбран' }}
            </span>
            <UiButton
              v-else size="sm" :aria-label="`Выбрать: ${person.full_name}`" class="shrink-0"
              @click="choose(person)"
            >
              Выбрать
            </UiButton>
          </li>
        </ul>
      </UiScrollList>
      <div class="flex flex-wrap justify-end gap-2">
        <UiButton variant="ghost" @click="open = false">Отмена</UiButton>
        <UiButton type="submit" variant="primary" :disabled="!valid || loading">Выбрать новую персону</UiButton>
      </div>
    </form>
  </UiDialog>
</template>
