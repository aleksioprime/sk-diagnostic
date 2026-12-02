<script setup>
import { ref, watch } from 'vue'
import QRCode from 'qrcode'
import { UiButton, UiCopyField, UiDialog } from 'sk-ui'

const props = defineProps({ url: { type: String, required: true } })
const open = defineModel('open', { type: Boolean, default: false })
const image = ref('')
const error = ref('')

watch([open, () => props.url], async ([visible, url], _, onCleanup) => {
  image.value = ''
  error.value = ''
  if (!visible || !url) return
  let cancelled = false
  onCleanup(() => { cancelled = true })
  try {
    const data = await QRCode.toDataURL(url, { width: 640, margin: 4 })
    if (!cancelled) image.value = data
  } catch {
    if (!cancelled) error.value = 'Не удалось создать QR-код. Адрес можно открыть по ссылке.'
  }
}, { immediate: true })
</script>

<template>
  <UiDialog v-model:open="open" title="Вход в диагностику">
    <img v-if="image" :src="image" alt="QR-код для входа в диагностику" class="mx-auto aspect-square w-full max-w-sm" />
    <p v-else-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <UiCopyField :value="url" :label="url" variant="link" />
    <UiButton class="justify-self-start" @click="open = false">Закрыть</UiButton>
  </UiDialog>
</template>
