<script setup>
import { onMounted, ref } from 'vue'
import { getPerson, listClasses, updatePerson } from '@/api/diagnostic'
import { errorMessage, SkeletonList, UiButton, UiDialog, UiInput, UiSelect, UiSwitch } from 'sk-ui'
import { detailedError } from '@/utils/apiErrors'

const props = defineProps({ personId: { type: [Number, String], required: true } })
const emit = defineEmits(['saved', 'cancel'])

const FIELDS = ['last_name', 'first_name', 'middle_name', 'email', 'gender', 'birth_date', 'class_id', 'is_student', 'is_employee']

const form = ref(null)
const original = ref(null)
const classes = ref([])
const password = ref('')
const error = ref('')
const saving = ref(false)

onMounted(async () => {
  try {
    const [person, list] = await Promise.all([getPerson(props.personId), listClasses()])
    original.value = person
    form.value = { ...person, email: person.email ?? '', birth_date: person.birth_date ?? '' }
    classes.value = list
  } catch (e) {
    error.value = errorMessage(e)
  }
})

// Пустые поля даты и почты уходят как null: иначе сервер не примет пустую строку
const normalized = (name) => (['email', 'birth_date'].includes(name) && form.value[name] === '' ? null : form.value[name])

async function save() {
  if (saving.value) return
  error.value = ''
  if (password.value && password.value.length < 8) {
    error.value = 'Пароль должен быть не короче 8 символов'
    return
  }
  const body = {}
  for (const name of FIELDS) {
    if (normalized(name) !== original.value[name]) body[name] = normalized(name)
  }
  if (password.value) body.password = password.value
  saving.value = true
  try {
    emit('saved', await updatePerson(props.personId, body))
  } catch (e) {
    error.value = detailedError(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiDialog open title="Данные пользователя" :busy="saving" @update:open="!$event && emit('cancel')">
    <div data-people-dialog class="grid gap-3">
      <p v-if="error" role="alert" class="whitespace-pre-line rounded-control bg-red-100 px-3 py-2 text-sm text-red-800">{{ error }}</p>
      <SkeletonList v-if="!form && !error" />
      <form v-if="form" class="grid gap-4" novalidate @submit.prevent="save">
        <fieldset :disabled="saving" class="grid min-w-0 items-start gap-3 text-sm sm:grid-cols-2">
          <UiInput v-model="form.last_name" label="Фамилия" />
          <UiInput v-model="form.first_name" label="Имя" />
          <UiInput v-model="form.middle_name" label="Отчество" />
          <UiInput v-model="form.email" label="Email" type="email" autocomplete="off" />
          <UiInput v-model="form.birth_date" label="Дата рождения" type="date" />
          <div class="grid content-start gap-1.5">
            <span class="font-medium">Пол</span>
            <UiSelect v-model="form.gender" aria-label="Пол" class="w-full">
              <option :value="null">Не указан</option>
              <option value="female">Женский</option>
              <option value="male">Мужской</option>
            </UiSelect>
          </div>
          <div class="grid content-start gap-1.5">
            <span class="font-medium">Класс</span>
            <UiSelect v-model="form.class_id" aria-label="Класс" class="w-full">
              <option :value="null">Без класса</option>
              <option v-for="item in classes" :key="item.id" :value="item.id">{{ item.name }}</option>
            </UiSelect>
          </div>
          <UiInput
            v-model="password"
            label="Новый пароль"
            type="text"
            autocomplete="off"
            :hint="original.has_password ? 'Оставьте пустым, чтобы сохранить текущий пароль.' : 'Пароль ещё не задан.'"
          />
          <div class="flex flex-wrap items-center gap-x-4 sm:col-span-2">
            <UiSwitch v-model="form.is_student" label="Ученик" />
            <UiSwitch v-model="form.is_employee" label="Сотрудник" />
          </div>
        </fieldset>
        <div class="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
          <UiButton variant="ghost" :disabled="saving" @click="emit('cancel')">Отмена</UiButton>
          <UiButton type="submit" variant="primary" :loading="saving">Сохранить</UiButton>
        </div>
      </form>
    </div>
  </UiDialog>
</template>
