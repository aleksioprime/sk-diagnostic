<script setup>
import { ref, watch } from 'vue'
import QRCode from 'qrcode'
import { UiButton, UiCopyField, UiDialog } from 'sk-ui'

const props = defineProps({
  url: { type: String, required: true },
  title: { type: String, default: 'Вход в диагностику' },
  busy: { type: Boolean, default: false },
  showPlaceholder: { type: Boolean, default: false },
  linkLabel: { type: String, default: '' },
})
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
  <UiDialog v-model:open="open" :title="title" :busy="busy">
    <slot />
    <div
      v-if="image || showPlaceholder" class="relative mx-auto grid aspect-square w-full max-w-sm place-items-center"
      :class="!image && 'rounded-card border border-dashed border-line bg-canvas text-ink-muted'"
    >
      <img v-if="image" :src="image" alt="QR-код для входа в диагностику" class="absolute inset-0 h-full w-full object-contain" />
      <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" class="size-12 opacity-50" aria-hidden="true">
        <path d="M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h3v3h-3zm4 4h3v3h-3zm0-4h3m-7 7h2" />
      </svg>
    </div>
    <p v-if="error" role="alert" class="text-sm text-red-700">{{ error }}</p>
    <UiCopyField v-if="url" :value="url" :label="linkLabel || url" variant="link" />
    <div v-else-if="showPlaceholder" class="flex h-9 items-center px-2" aria-hidden="true">
      <span class="h-4 w-44 max-w-full rounded-control bg-line opacity-60" />
    </div>
    <div class="gap-2" :class="showPlaceholder ? 'grid grid-cols-3' : 'flex flex-wrap'">
      <slot name="actions" />
      <UiButton :disabled="busy" :class="showPlaceholder && 'px-1.5! text-xs sm:text-sm'" @click="open = false">Закрыть</UiButton>
    </div>
  </UiDialog>
</template>
