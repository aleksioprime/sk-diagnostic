<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { errorMessage, SkeletonTable, UiBadge, UiButton, UiCard, UiInput, UiSelect, UiSwitch, UiTable, useUrlQuery } from 'sk-ui'
import {
  createUser, fetchPersons, fetchPsychologists, fetchSyncRuns, fetchUsers, setPersonAdmin, setPsychologist, startSync,
  updateUser,
} from '@/api/people'
import { updatePerson } from '@/api/diagnostic'
import PersonEditCard from '@/components/PersonEditCard.vue'
import { useAuthStore } from '@/stores/auth'
import { useListPage } from '@/utils/useListPage'

const auth = useAuthStore()
const PAGE = 50

const page = ref({ items: [], total: 0 })
const loading = ref(false)
const error = ref('')

const syncRuns = ref([])
const syncError = ref('')
const syncing = ref(false)

const kinds = [
  { value: '', label: 'Все' },
  { value: 'student', label: 'Ученики' },
  { value: 'employee', label: 'Сотрудники' },
  { value: 'external', label: 'Внешние' },
]
const personColumns = [
  { key: 'name', label: 'ФИО', primary: true },
  { key: 'kind', label: 'Тип' },
  { key: 'group', label: 'Класс или подразделение' },
  { key: 'email', label: 'Email' },
  { key: 'roles', label: 'Роли', fullWidth: true, mobileLabel: false },
]
const userColumns = [
  { key: 'email', label: 'Email', primary: true },
  { key: 'person', label: 'Персона' },
  { key: 'last_login', label: 'Последний вход' },
  { key: 'roles', label: 'Роли', fullWidth: true, mobileLabel: false },
  { key: 'password', label: 'Пароль' },
  { key: 'access', label: 'Доступ' },
]
const { route, setQuery } = useUrlQuery()
const tab = computed({
  get: () => route.query.tab === 'users' ? 'users' : 'persons',
  set: (value) => {
    if (value !== tab.value) setQuery({ tab: value === 'users' ? value : undefined, kind: undefined, page: undefined })
  },
})
const kind = computed({
  get: () => tab.value === 'persons' ? (kinds.find(({ value }) => value === route.query.kind)?.value ?? '') : '',
  set: (value) => {
    if (value !== kind.value) setQuery({ kind: value || undefined, page: undefined })
  },
})
const { search, searchTerm, offset, fitTotal } = useListPage(route, setQuery, PAGE, { filters: [tab, kind] })
const syncStatus = {
  running: ['warning', 'идёт'],
  success: ['success', 'завершена'],
  failed: ['danger', 'ошибка'],
}

let lastLoad = 0
async function load() {
  const request = ++lastLoad
  loading.value = true
  error.value = ''
  try {
    const params = { search: searchTerm.value, offset: offset.value, limit: PAGE }
    const result = tab.value === 'persons' ? await fetchPersons({ ...params, kind: kind.value }) : await fetchUsers(params)
    if (request !== lastLoad) return
    page.value = result
    fitTotal(result.total)
  } catch (e) {
    if (request === lastLoad) error.value = errorMessage(e)
  } finally {
    if (request === lastLoad) loading.value = false
  }
}

async function loadSync() {
  try {
    syncRuns.value = await fetchSyncRuns()
  } catch {
    syncRuns.value = []
  }
}

watch([tab, kind, offset, searchTerm], ([activeTab], [previousTab]) => {
  if (activeTab !== previousTab) page.value = { items: [], total: 0 }
  load()
}, { immediate: true })

async function runSync(mode) {
  syncing.value = true
  syncError.value = ''
  try {
    await startSync(mode)
    await loadSync()
  } catch (e) {
    syncError.value = errorMessage(e)
  } finally {
    syncing.value = false
  }
}

const updatingUsers = ref(new Set())
const updatingPersons = ref(new Set())
const psychologistIds = ref(null)
const roleError = ref('')

async function loadRoles() {
  roleError.value = ''
  try {
    psychologistIds.value = new Set((await fetchPsychologists()).map((person) => person.user_id))
  } catch (e) {
    roleError.value = errorMessage(e)
  }
}

async function changeUser(user, field, value) {
  updatingUsers.value.add(user.id)
  error.value = ''
  try {
    Object.assign(user, await updateUser(user.id, { [field]: value }))
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    updatingUsers.value.delete(user.id)
  }
}

// Права человеку из справочника до его первого входа: учётная запись создаётся по email из SkolStream
async function togglePersonAdmin(person, value) {
  updatingPersons.value.add(person.id)
  error.value = ''
  try {
    Object.assign(person, await setPersonAdmin(person.id, value))
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    updatingPersons.value.delete(person.id)
  }
}

function personAdminLocked(person) {
  if (person.user_id && person.user_id === auth.user?.id) return 'Свои права снять нельзя'
  if (!person.email) return 'Нет email'
  if (!person.is_active && !person.is_superuser) return 'Отключён в SkolStream'
  return ''
}

function psychologistLocked(id, person, userActive = true) {
  if (!psychologistIds.value) return 'Роли ещё не загружены'
  if (psychologistIds.value.has(id)) return ''
  if (!id && !person?.email) return 'Нет email'
  if (!userActive || person?.is_active === false) return 'Учётная запись отключена'
  return ''
}

async function changePsychologist(group, row, enabled) {
  const isPerson = group === 'persons'
  const pending = isPerson ? updatingPersons.value : updatingUsers.value
  pending.add(row.id)
  error.value = ''
  try {
    const result = await setPsychologist(group, row.id, enabled)
    if (isPerson) row.user_id = result.user_id
    if (result.is_psychologist) psychologistIds.value.add(result.user_id)
    else psychologistIds.value.delete(result.user_id)
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    pending.delete(row.id)
  }
}

const newUser = ref({ email: '', full_name: '', password: '', is_employee: true, is_student: false, is_superuser: false })
const newUserRole = computed({
  get: () => newUser.value.is_employee ? 'employee' : newUser.value.is_student ? 'student' : 'external',
  set: (value) => {
    newUser.value.is_employee = value === 'employee'
    newUser.value.is_student = value === 'student'
  },
})
const creating = ref(false)
const notice = ref('')
const passwordFor = ref(null)
// Редактируется человек не из SkolStream: id персоны
const editing = ref(null)

async function personSaved(person) {
  notice.value = `Сохранено: ${[person.last_name, person.first_name].filter(Boolean).join(' ') || person.email}`
  editing.value = null
  await load()
}
const newPassword = ref('')

async function create() {
  error.value = ''
  notice.value = ''
  // Ученик не из SkolStream входит только по паролю: без него он не попадёт в сервис
  if (newUser.value.is_student && !newUser.value.password) {
    error.value = 'Задайте пароль: ученик не из SkolStream входит только по нему'
    return
  }
  creating.value = true
  try {
    const { is_student: isStudent, ...fields } = newUser.value
    const user = await createUser({ ...fields, password: fields.password || null })
    if (isStudent && user.person) await updatePerson(user.person.id, { is_student: true })
    notice.value = `Создан ${user.email}${user.has_password ? ': можно входить по паролю' : ''}`
    newUser.value = { email: '', full_name: '', password: '', is_employee: true, is_student: false, is_superuser: false }
    if (tab.value === 'users') await load()
    else await setQuery({ tab: 'users', kind: undefined, page: undefined })
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    creating.value = false
  }
}

async function setPassword(user) {
  updatingUsers.value.add(user.id)
  error.value = ''
  notice.value = ''
  try {
    Object.assign(user, await updateUser(user.id, { password: newPassword.value }))
    notice.value = `Пароль для ${user.email} задан. Передайте его лично.`
    passwordFor.value = null
    newPassword.value = ''
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    updatingUsers.value.delete(user.id)
  }
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' }) : '—'
}

onMounted(loadSync)
onMounted(loadRoles)
</script>

<template>
  <div class="grid gap-6">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold">Люди</h1>
        <p class="mt-1 text-ink-muted">Ученики и сотрудники приходят из SkolStream, внешние участники регистрируются сами.</p>
      </div>
    </div>

    <UiCard>
      <template #title>Синхронизация со SkolStream</template>
      <div class="flex flex-wrap items-center gap-3">
        <UiButton :loading="syncing" @click="runSync('incremental')">Обновить изменения</UiButton>
        <UiButton variant="ghost" :disabled="syncing" @click="runSync('full')">Полная выгрузка</UiButton>
        <span class="text-sm text-ink-muted">Изменения каждые 10 минут, полная выгрузка ночью</span>
      </div>
      <p v-if="syncError" role="alert" class="mt-3 text-sm text-red-700">{{ syncError }}</p>
      <ul v-if="syncRuns.length" class="mt-4 grid gap-2 text-sm">
        <li v-for="run in syncRuns.slice(0, 3)" :key="run.id" class="flex flex-wrap items-center gap-2">
          <UiBadge :tone="syncStatus[run.status]?.[0] ?? 'neutral'">{{ syncStatus[run.status]?.[1] ?? run.status }}</UiBadge>
          <span>{{ formatDate(run.started_at) }}</span>
          <span class="text-ink-muted">{{ run.mode === 'full' ? 'полная' : 'изменения' }}</span>
          <span v-if="run.status === 'success'" class="text-ink-muted">
            · людей {{ run.stats.persons ?? 0 }}, классов {{ run.stats.classes ?? 0 }}, отключено {{ run.stats.deactivated ?? 0 }}
          </span>
          <span v-if="run.error" class="text-red-700">· {{ run.error }}</span>
        </li>
      </ul>
    </UiCard>

    <UiCard>
      <template #title>Новый пользователь</template>
      <form class="grid items-start gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4" @submit.prevent="create">
        <UiInput v-model="newUser.email" label="Email" type="email" required />
        <UiInput v-model="newUser.full_name" label="ФИО" />
        <UiInput v-model="newUser.password" :label="newUser.is_student ? 'Пароль' : 'Пароль (необязательно)'" type="text" minlength="8" :required="newUser.is_student" autocomplete="off" />
        <div class="grid min-w-0 gap-1.5">
          <span id="new-user-role" class="font-medium">Тип пользователя</span>
          <UiSelect v-model="newUserRole" aria-labelledby="new-user-role" class="w-full">
            <option value="employee">Сотрудник</option>
            <option value="student">Ученик</option>
            <option value="external">Внешний участник</option>
          </UiSelect>
        </div>
        <div class="flex flex-wrap items-center justify-between gap-3 sm:col-span-2 lg:col-span-4">
          <UiSwitch v-model="newUser.is_superuser" label="Администратор" />
          <UiButton type="submit" variant="primary" :loading="creating">Создать</UiButton>
        </div>
      </form>
      <p class="mt-3 text-sm text-ink-muted">Пароль нужен, пока не настроена отправка писем. Ученика не из SkolStream психолог добавляет в выдачу поиском. Такой ученик входит по паролю. Данные внешних людей меняются по клику на имя в списке.</p>
    </UiCard>

    <p v-if="notice" role="status" class="rounded-control bg-green-100 px-4 py-3 text-green-800">{{ notice }}</p>

    <div class="flex flex-wrap items-center gap-3">
      <div class="flex flex-wrap gap-1" role="group" aria-label="Список людей">
        <UiButton
          v-for="item in [{ id: 'persons', label: 'Персоны' }, { id: 'users', label: 'Учётные записи' }]"
          :key="item.id"
          size="sm"
          :variant="tab === item.id ? 'primary' : 'secondary'"
          :aria-pressed="tab === item.id"
          @click="tab = item.id"
        >
          {{ item.label }}
        </UiButton>
      </div>
      <UiInput v-model="search" type="search" placeholder="Фамилия или email" aria-label="Поиск" class="min-w-0 basis-full sm:flex-1 sm:max-w-xs" />
      <UiSelect v-if="tab === 'persons'" v-model="kind" aria-label="Тип">
        <option v-for="item in kinds" :key="item.value" :value="item.value">{{ item.label }}</option>
      </UiSelect>
      <span class="text-sm text-ink-muted">Найдено: {{ page.total }}</span>
    </div>

    <p v-if="error" role="alert" class="rounded-control bg-red-100 px-4 py-3 text-red-800">{{ error }}</p>
    <div v-if="roleError" role="alert" class="flex flex-wrap items-center gap-2 text-sm text-red-700">
      <span>Не удалось загрузить роли психологов. {{ roleError }}</span>
      <UiButton size="sm" @click="loadRoles">Повторить</UiButton>
    </div>

    <PersonEditCard v-if="editing" :key="editing" :person-id="editing" @saved="personSaved" @cancel="editing = null" />

    <div :aria-busy="loading">
      <SkeletonTable v-if="loading && !page.items.length" :rows="6" :columns="5" />
      <p v-else-if="!page.items.length" class="rounded-card border border-line bg-surface px-4 py-8 text-center text-ink-muted">
        {{ search || kind ? 'Никого не нашли. Измените фильтры.' : 'Пока пусто. Запустите синхронизацию со SkolStream.' }}
      </p>
      <UiTable v-else-if="tab === 'persons'" label="Персоны" :columns="personColumns" :rows="page.items">
        <template #cell-name="{ row: person }">
          <button v-if="person.is_external" type="button" class="text-left font-medium text-brand-700 hover:underline" title="Изменить данные" @click="editing = person.id">
            {{ person.full_name || person.email || 'Без имени' }}
          </button>
          <span v-else class="font-medium">{{ person.full_name || '-' }}</span>
        </template>
        <template #cell-kind="{ row: person }">
          <div class="flex flex-wrap gap-1">
            <UiBadge v-if="person.is_student" tone="brand">ученик</UiBadge>
            <UiBadge v-if="person.is_employee" tone="success">сотрудник</UiBadge>
            <UiBadge v-if="person.is_external">внешний</UiBadge>
            <UiBadge v-if="!person.is_active" tone="danger">неактивен</UiBadge>
          </div>
        </template>
        <template #cell-group="{ row: person }">
          {{ person.study_class?.name || person.departments.map((d) => d.name).join(', ') || person.organization || '-' }}
        </template>
        <template #cell-email="{ row: person }">{{ person.email || '-' }}</template>
        <template #cell-roles="{ row: person }">
          <div class="flex flex-wrap gap-x-4 md:grid md:justify-items-start">
            <UiSwitch
              :model-value="person.is_superuser"
              label="Администратор"
              :disabled="!!personAdminLocked(person)"
              :loading="updatingPersons.has(person.id)"
              :title="personAdminLocked(person) || 'Права администратора сервиса'"
              class="whitespace-nowrap"
              @update:model-value="togglePersonAdmin(person, $event)"
            />
            <UiSwitch
              :model-value="psychologistIds?.has(person.user_id) ?? false"
              label="Психолог"
              :disabled="!!psychologistLocked(person.user_id, person)"
              :loading="updatingPersons.has(person.id)"
              :title="psychologistLocked(person.user_id, person) || 'Создание выдач и доступ к назначенным диагностикам'"
              class="whitespace-nowrap"
              @update:model-value="changePsychologist('persons', person, $event)"
            />
          </div>
        </template>
      </UiTable>
      <UiTable v-else label="Учётные записи" :columns="userColumns" :rows="page.items">
        <template #cell-email="{ row: user }">
          <button v-if="user.person?.is_external" type="button" class="text-left font-medium text-brand-700 hover:underline" title="Изменить данные" @click="editing = user.person.id">
            {{ user.email }}
          </button>
          <span v-else class="font-medium">{{ user.email }}</span>
        </template>
        <template #cell-person="{ row: user }">{{ user.person?.full_name || '-' }}</template>
        <template #cell-last_login="{ row: user }">{{ formatDate(user.last_login_at) }}</template>
        <template #cell-roles="{ row: user }">
          <div class="flex flex-wrap gap-x-4 md:grid md:justify-items-start">
            <UiSwitch
              :model-value="!!user.person?.is_employee"
              label="Сотрудник"
              :loading="updatingUsers.has(user.id)"
              class="whitespace-nowrap"
              @update:model-value="changeUser(user, 'is_employee', $event)"
            />
            <UiSwitch
              :model-value="user.is_superuser"
              label="Администратор"
              :disabled="user.id === auth.user?.id"
              :loading="updatingUsers.has(user.id)"
              class="whitespace-nowrap"
              @update:model-value="changeUser(user, 'is_superuser', $event)"
            />
            <UiSwitch
              :model-value="psychologistIds?.has(user.id) ?? false"
              label="Психолог"
              :disabled="!!psychologistLocked(user.id, user.person, user.is_active)"
              :loading="updatingUsers.has(user.id)"
              :title="psychologistLocked(user.id, user.person, user.is_active) || 'Создание выдач и доступ к назначенным диагностикам'"
              class="whitespace-nowrap"
              @update:model-value="changePsychologist('users', user, $event)"
            />
          </div>
        </template>
        <template #cell-password="{ row: user }">
          <form v-if="passwordFor === user.id" class="grid gap-1" @submit.prevent="setPassword(user)">
            <UiInput v-model="newPassword" minlength="8" required autocomplete="off" aria-label="Новый пароль" :disabled="updatingUsers.has(user.id)" />
            <UiButton size="sm" type="submit" class="justify-self-start" :loading="updatingUsers.has(user.id)">OK</UiButton>
          </form>
          <UiButton v-else size="sm" variant="ghost" class="whitespace-nowrap" @click="(passwordFor = user.id), (newPassword = '')">
            {{ user.has_password ? 'Сменить' : 'Задать' }}
          </UiButton>
        </template>
        <template #cell-access="{ row: user }">
          <UiButton size="sm" variant="ghost" class="whitespace-nowrap" :disabled="user.id === auth.user?.id || updatingUsers.has(user.id)" @click="changeUser(user, 'is_active', !user.is_active)">
            {{ user.is_active ? 'Отключить' : 'Включить' }}
          </UiButton>
        </template>
      </UiTable>
    </div>

    <div v-if="page.total > PAGE" class="flex items-center gap-3 text-sm">
      <UiButton size="sm" :disabled="offset === 0" @click="offset = Math.max(0, offset - PAGE)">Назад</UiButton>
      <span>{{ offset + 1 }}–{{ Math.min(offset + PAGE, page.total) }} из {{ page.total }}</span>
      <UiButton size="sm" :disabled="offset + PAGE >= page.total" @click="offset += PAGE">Дальше</UiButton>
    </div>
  </div>
</template>
