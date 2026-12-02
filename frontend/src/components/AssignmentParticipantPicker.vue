<script setup>
import { computed, ref, watch } from 'vue'
import { errorMessage, UiButton, UiInput } from 'sk-ui'
import { searchParticipants } from '@/api/diagnostic'

const props = defineProps({
  excluded: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false },
})
const selected = defineModel({ type: Array, default: () => [] })
const query = ref('')
const matches = ref([])
const loading = ref(false)
const error = ref('')
const available = computed(() => {
  const excluded = new Set([...props.excluded, ...selected.value.map((person) => person.person_id)])
  return matches.value.filter((person) => !excluded.has(person.person_id))
})
const limitReached = computed(() => selected.value.length >= 100)

watch(query, (value, _, onCleanup) => {
  matches.value = []
  error.value = ''
  const term = value.trim()
  loading.value = term.length >= 2
  if (!loading.value) return
  let cancelled = false
  const timer = setTimeout(async () => {
    try {
      const results = await searchParticipants(term)
      if (!cancelled) matches.value = results
    } catch (e) {
      if (!cancelled) error.value = errorMessage(e)
    } finally {
      if (!cancelled) loading.value = false
    }
  }, 250)
  onCleanup(() => {
    cancelled = true
    clearTimeout(timer)
  })
})

function choose(person) {
  selected.value = [...selected.value, person]
  query.value = ''
}

function remove(id) {
  selected.value = selected.value.filter((person) => person.person_id !== id)
}
</script>

<template>
  <div class="grid min-w-0 gap-2">
    <UiInput
      v-model="query" type="search" label="Поиск по ФИО" maxlength="100" placeholder="Например, Иванова Анна"
      :disabled="disabled || limitReached" autofocus @keydown.enter.prevent
    />
    <p v-if="limitReached" role="status" class="text-sm text-ink-muted">За один раз можно выбрать до 100 участников.</p>
    <p v-else-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <p v-else-if="loading" role="status" class="text-sm text-ink-muted">Ищем…</p>
    <ul v-else-if="available.length" class="max-h-44 overflow-y-auto rounded-control border border-line bg-surface">
      <li v-for="person in available" :key="person.person_id">
        <button type="button" class="w-full px-3 py-2 text-left text-sm hover:bg-brand-50" :disabled="disabled" @click="choose(person)">
          {{ person.full_name }}
          <span v-if="person.class_name || person.email" class="block text-xs text-ink-muted">{{ [person.class_name, person.email].filter(Boolean).join(' · ') }}</span>
        </button>
      </li>
    </ul>
    <p v-else-if="query.trim().length >= 2" role="status" class="text-sm text-ink-muted">Подходящих участников нет.</p>
    <ul v-if="selected.length" class="flex flex-wrap gap-2" aria-label="Выбранные участники">
      <li v-for="person in selected" :key="person.person_id" class="flex min-w-0 items-center gap-1 rounded-control bg-brand-50 py-1 pl-2 pr-1 text-sm">
        <span class="min-w-0 wrap-anywhere">{{ person.full_name }}</span>
        <UiButton size="sm" variant="ghost" class="shrink-0 px-2!" :disabled="disabled" :aria-label="`Убрать ${person.full_name} из выбранных`" @click="remove(person.person_id)">×</UiButton>
      </li>
    </ul>
  </div>
</template>
