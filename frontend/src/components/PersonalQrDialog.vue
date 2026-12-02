<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { errorMessage, UiButton } from 'sk-ui'
import { issuePersonalAccess, revokePersonalAccess } from '@/api/diagnostic'
import AccessQrDialog from '@/components/AccessQrDialog.vue'
import { formatDateTime } from '@/utils/format'
import { personalQrUrl } from '@/utils/personalQr'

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
const replacementHint = 'Прежний доступ отключится, а ответы останутся'
const url = computed(() => code.value ? personalQrUrl(router, props.attempt.id, code.value.code) : '')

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
  <AccessQrDialog
    v-model:open="open" :url="url" :busy="!!busy" title="Личный QR-код" link-label="Ссылка на прохождение" show-placeholder
  >
    <p class="font-medium">{{ attempt.student.full_name }}</p>
    <div class="grid text-sm text-ink-muted">
      <span class="invisible col-start-1 row-start-1" aria-hidden="true">{{ replacementHint }}</span>
      <p class="col-start-1 row-start-1" :role="revoked ? 'status' : undefined">
        <template v-if="code">Действует до {{ formatDateTime(code.expires_at) }}</template>
        <template v-else-if="revoked">Личный доступ отозван.</template>
        <template v-else-if="attempt.has_personal_access && canIssue">{{ replacementHint }}</template>
      </p>
    </div>
    <p v-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <template #actions>
      <UiButton
        v-if="canIssue" variant="primary" class="min-w-0 gap-1! px-1.5! text-xs leading-tight sm:text-sm"
        :disabled="!!busy" :loading="busy === 'issue'" @click="changeAccess('issue')"
      >
        {{ busy === 'issue' ? 'Выдаём…' : attempt.has_personal_access ? 'Выдать новый код' : 'Выдать код' }}
      </UiButton>
      <UiButton
        variant="danger-outline" class="min-w-0 gap-1! px-1.5! text-xs leading-tight sm:text-sm"
        :class="!attempt.has_personal_access && 'invisible'" :disabled="!!busy || !attempt.has_personal_access"
        :loading="busy === 'revoke'" @click="changeAccess('revoke')"
      >
        {{ busy === 'revoke' ? 'Отзываем…' : 'Отозвать доступ' }}
      </UiButton>
    </template>
  </AccessQrDialog>
</template>
