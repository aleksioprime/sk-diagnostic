<script setup>
import { computed, onMounted, ref } from 'vue'
import { errorMessage, UiButton, UiDialog, UiScrollList, UiSwitch } from 'sk-ui'
import { getAssignmentEditors, setAssignmentEditors } from '@/api/diagnostic'

const props = defineProps({ assignmentId: { type: String, required: true } })
const open = defineModel('open', { type: Boolean, default: false })
const emit = defineEmits(['saved'])

const settings = ref(null)
const restricted = ref(false)
const selected = ref([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const people = computed(() => settings.value?.can_manage ? settings.value.available : settings.value?.editors ?? [])
const dirty = computed(() => {
  if (!settings.value) return false
  const saved = settings.value.editors
  return restricted.value !== settings.value.editors_only || saved.length !== selected.value.length ||
    saved.some((person) => !selected.value.includes(person.user_id))
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    settings.value = await getAssignmentEditors(props.assignmentId)
    restricted.value = settings.value.editors_only
    selected.value = settings.value.editors.map((person) => person.user_id)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!settings.value?.can_manage || !dirty.value || saving.value) return
  saving.value = true
  error.value = ''
  try {
    await setAssignmentEditors(props.assignmentId, { editors_only: restricted.value, user_ids: selected.value })
    emit('saved')
    open.value = false
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <UiDialog v-model:open="open" title="Редакторы выдачи" :busy="saving">
    <p v-if="loading" role="status" class="text-sm text-ink-muted">Загружаем настройки доступа…</p>
    <p v-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <UiButton v-if="error && !settings" @click="load">Повторить</UiButton>

    <form v-if="settings" class="grid gap-3" @submit.prevent="save">
      <UiSwitch
        v-if="settings.can_manage"
        v-model="restricted"
        label="Ограничить доступ к выдаче"
        :hint="settings.author ? 'Доступ сохранят администраторы, автор и выбранные психологи.' : 'Доступ сохранят администраторы и выбранные психологи.'"
        :disabled="saving"
      />
      <p v-if="!settings.can_manage" class="text-sm text-ink-muted">
        {{ settings.author
          ? 'Список редакторов меняет автор выдачи или администратор.'
          : 'У этой выдачи не указан автор. Список редакторов меняет администратор.' }}
      </p>
      <p v-if="!restricted" class="text-sm text-ink-muted">Выдачу видят все психологи.</p>
      <template v-else>
        <UiScrollList v-if="settings.author || people.length" label="Редакторы" class="max-h-[min(18rem,45dvh)]">
          <ul class="divide-y divide-line">
            <li v-if="settings.author" class="wrap-anywhere px-3 py-2 text-sm">
              <span>{{ settings.author.full_name }}</span>
              <span class="ml-2 text-xs text-ink-muted">Автор выдачи</span>
            </li>
            <li v-for="person in people" :key="person.user_id">
              <label v-if="settings.can_manage" class="flex items-start gap-3 px-3 py-2 text-sm hover:bg-brand-50">
                <input
                  v-model="selected"
                  type="checkbox"
                  class="mt-0.5"
                  :value="person.user_id"
                  :disabled="saving || (selected.length >= 100 && !selected.includes(person.user_id))"
                />
                <span class="min-w-0 wrap-anywhere">{{ person.full_name }}</span>
              </label>
              <span v-else class="block wrap-anywhere px-3 py-2 text-sm">{{ person.full_name }}</span>
            </li>
          </ul>
        </UiScrollList>
        <p v-if="settings.can_manage && !people.length" class="text-sm text-ink-muted">Нет психологов, которых можно добавить.</p>
      </template>

      <div class="flex flex-wrap gap-2">
        <UiButton v-if="settings.can_manage" type="submit" variant="primary" :disabled="!dirty" :loading="saving">
          Сохранить
        </UiButton>
        <UiButton variant="ghost" :disabled="saving" @click="open = false">Закрыть</UiButton>
      </div>
    </form>
  </UiDialog>
</template>
