<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import QRCode from 'qrcode'
import { errorMessage, UiButton, UiDialog, UiScrollList } from 'sk-ui'
import { issuePrintCodes } from '@/api/diagnostic'
import { formatDateTime } from '@/utils/format'
import { personalQrUrl } from '@/utils/personalQr'

const props = defineProps({
  assignmentId: { type: String, required: true },
  assignmentTitle: { type: String, required: true },
})
const open = defineModel('open', { type: Boolean, default: false })
const emit = defineEmits(['issued'])
const router = useRouter()
const batch = ref(null)
const cards = ref([])
const sheet = ref(null)
const busy = ref('')
const error = ref('')
const rows = computed(() => Array.from({ length: Math.ceil(cards.value.length / 3) }, (_, index) => (
  cards.value.slice(index * 3, index * 3 + 3)
)))

async function prepare() {
  if (busy.value) return
  busy.value = 'prepare'
  error.value = ''
  try {
    if (!batch.value) {
      batch.value = await issuePrintCodes(props.assignmentId)
      emit('issued', batch.value.codes.map((item) => item.attempt_id))
    }
    cards.value = await Promise.all(batch.value.codes.map(async ({ attempt_id, full_name, code }) => ({
      id: attempt_id,
      name: full_name || 'Без имени',
      image: await QRCode.toDataURL(personalQrUrl(router, attempt_id, code), { width: 480, margin: 4 }),
    })))
  } catch (e) {
    error.value = errorMessage(e, 'Не удалось подготовить QR-коды. Попробуйте ещё раз.')
  } finally {
    busy.value = ''
  }
}

async function print() {
  if (busy.value || !sheet.value) return
  if (Date.parse(batch.value.expires_at) <= Date.now()) {
    error.value = 'Срок действия кодов истёк. Подготовьте новые коды.'
    batch.value = null
    cards.value = []
    return
  }
  busy.value = 'print'
  error.value = ''
  try {
    await Promise.all(Array.from(sheet.value.querySelectorAll('img'), (image) => image.decode()))
    window.print()
  } catch {
    error.value = 'Не удалось загрузить QR-коды для печати. Попробуйте ещё раз.'
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <UiDialog v-model:open="open" title="Распечатать личные QR-коды" :busy="!!busy">
    <p v-if="!batch" class="text-sm text-ink-muted">
      Новые коды заменят ранее выданные, если их ещё не активировали. Участники с активным доступом по QR смогут продолжить тест.
    </p>
    <p v-if="batch?.active_sessions" class="text-sm text-ink-muted">Уже активировали QR-код и могут продолжить тест: {{ batch.active_sessions }}.</p>
    <p v-if="batch && !batch.codes.length" role="status" class="text-sm text-ink-muted">Для этой выдачи сейчас нет кодов для печати.</p>
    <template v-if="cards.length">
      <p class="text-sm text-ink-muted">Кодов для печати: {{ cards.length }}. Действуют до {{ formatDateTime(batch.expires_at) }}.</p>
      <UiScrollList label="Личные QR-коды участников" class="max-h-[min(50dvh,26rem)]">
        <ul class="grid grid-cols-2 gap-3 p-3 sm:grid-cols-3">
          <li v-for="card in cards" :key="card.id" class="min-w-0">
            <figure class="grid justify-items-center text-center">
              <img :src="card.image" alt="QR-код для входа" class="aspect-square w-full max-w-36" />
              <figcaption class="wrap-anywhere text-sm font-medium">{{ card.name }}</figcaption>
            </figure>
          </li>
        </ul>
      </UiScrollList>
    </template>
    <p v-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <div class="flex flex-wrap gap-2">
      <UiButton v-if="cards.length" variant="primary" :loading="busy === 'print'" @click="print">Распечатать</UiButton>
      <UiButton v-else-if="!batch || batch.codes.length" variant="primary" :loading="busy === 'prepare'" @click="prepare">Подготовить коды</UiButton>
      <UiButton :disabled="!!busy" @click="open = false">Закрыть</UiButton>
    </div>
  </UiDialog>

  <Teleport to="body">
    <section v-if="cards.length" ref="sheet" class="personal-qr-sheet">
      <h1>{{ assignmentTitle }}</h1>
      <p>Личные QR-коды действуют до {{ formatDateTime(batch.expires_at) }}</p>
      <div v-for="row in rows" :key="row[0].id" class="personal-qr-sheet-row">
        <figure v-for="card in row" :key="card.id" class="personal-qr-sheet-card">
          <img :src="card.image" alt="QR-код для входа" />
          <figcaption>{{ card.name }}</figcaption>
        </figure>
      </div>
    </section>
  </Teleport>
</template>

<style>
.personal-qr-sheet {
  display: none;
}

@media print {
  @page diagnostic-personal-qr {
    size: A4 portrait;
    margin: 11mm;
  }

  html:has(body > .personal-qr-sheet) {
    overflow: visible !important;
  }

  body:has(> .personal-qr-sheet) > :not(.personal-qr-sheet) {
    display: none !important;
  }

  .personal-qr-sheet {
    page: diagnostic-personal-qr;
    display: block;
    color: #000;
    font-size: 11pt;
  }

  .personal-qr-sheet h1 {
    margin: 0 0 1mm;
    font-size: 16pt;
    font-weight: 700;
    break-after: avoid;
  }

  .personal-qr-sheet > p {
    margin: 0 0 4mm;
    break-after: avoid;
  }

  .personal-qr-sheet-row {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 3mm;
    margin-bottom: 3mm;
    break-inside: avoid;
  }

  .personal-qr-sheet-card {
    margin: 0;
    border: 0.25mm dashed #888;
    padding: 2mm;
    text-align: center;
    overflow-wrap: anywhere;
  }

  .personal-qr-sheet-card img {
    width: 40mm;
    height: 40mm;
    margin: 0 auto 1mm;
  }
}
</style>
