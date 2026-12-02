<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { errorMessage, UiButton } from 'sk-ui'
import { issuePersonalAccess, revokePersonalAccess } from '@/api/diagnostic'
import AccessQrDialog from '@/components/AccessQrDialog.vue'
import { formatDateTime } from '@/utils/format'

const props = defineProps({
  attempt: { type: Object, required: true },
  canIssue: { type: Boolean, required: true },
})
const open = defineModel('open', { type: Boolean, default: false })
const emit = defineEmits(['access-changed'])
const router = useRouter()
const code = ref(null)
const busy = ref('')
const error = ref('')
const revoked = ref(false)
const url = computed(() => {
  if (!code.value) return ''
  const { href } = router.resolve({ name: 'personal-attempt', params: { id: props.attempt.id }, hash: `#${code.value.code}` })
  return new URL(href, window.location.origin).href
})

async function changeAccess(action) {
  if (busy.value) return
  busy.value = action
  error.value = ''
  revoked.value = false
  try {
    if (action === 'issue') {
      code.value = await issuePersonalAccess(props.attempt.id)
      emit('access-changed', true)
    } else {
      await revokePersonalAccess(props.attempt.id)
      code.value = null
      revoked.value = true
      emit('access-changed', false)
    }
  } catch (e) {
    error.value = errorMessage(e)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <AccessQrDialog v-model:open="open" :url="url" :busy="!!busy" title="Личный QR-код">
    <p class="font-medium">{{ attempt.student.full_name }}</p>
    <p v-if="code" class="text-sm text-ink-muted">Одноразовый код действует до {{ formatDateTime(code.expires_at) }}. Покажите его этому участнику.</p>
    <p v-else-if="revoked" role="status" class="text-sm text-ink-muted">Личный доступ отозван.</p>
    <p v-else class="text-sm text-ink-muted">Участник сможет открыть эту попытку без входа в аккаунт.</p>
    <p v-if="attempt.has_personal_access && canIssue" class="text-sm text-ink-muted">Новый код отключит прежний доступ. Сохранённые ответы останутся.</p>
    <p v-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <template #actions>
      <UiButton v-if="canIssue" variant="primary" :disabled="!!busy" :loading="busy === 'issue'" @click="changeAccess('issue')">
        {{ attempt.has_personal_access ? 'Выдать новый код' : 'Выдать код' }}
      </UiButton>
      <UiButton v-if="attempt.has_personal_access" variant="danger-outline" :disabled="!!busy" :loading="busy === 'revoke'" @click="changeAccess('revoke')">
        Отозвать доступ
      </UiButton>
    </template>
  </AccessQrDialog>
</template>
