<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { UiButton, UiIcon } from 'sk-ui'

const props = defineProps({
  exportUrl: { type: String, required: true },
  active: { type: Boolean, required: true },
  busy: { type: String, default: '' },
})
const emit = defineEmits(['qr', 'recalculate', 'editors', 'toggle', 'delete'])
const id = useId()
const root = ref(null)
const menu = ref(null)
const open = ref(false)
const above = ref(false)
const maxHeight = ref(288)
const itemClass = 'flex min-h-9 w-full items-center gap-2 rounded-control px-3 py-1.5 text-left text-sm hover:bg-brand-50'

function trigger() {
  return root.value?.querySelector('button')
}

function items() {
  return [...(menu.value?.querySelectorAll('[role="menuitem"]') || [])]
}

function place() {
  const box = root.value?.getBoundingClientRect()
  if (!open.value || !box || !menu.value) return
  const below = window.innerHeight - box.bottom - 8
  const availableAbove = box.top - 8
  above.value = below < menu.value.scrollHeight && availableAbove > below
  maxHeight.value = Math.max(0, Math.min(288, above.value ? availableAbove : below))
}

async function show(last = false) {
  if (props.busy) return
  open.value = true
  await nextTick()
  place()
  const entries = items()
  entries[last ? entries.length - 1 : 0]?.focus({ preventScroll: true })
}

function close(refocus = false) {
  if (!open.value) return
  open.value = false
  if (refocus) trigger()?.focus()
}

function onOutside(event) {
  if (!root.value?.contains(event.target)) close()
}

function onFocusOut(event) {
  if (!root.value?.contains(event.relatedTarget)) close()
}

function move(event, step) {
  const entries = items()
  const index = entries.indexOf(event.target)
  entries[(index + step + entries.length) % entries.length]?.focus()
}

function choose(action) {
  close(true)
  emit(action)
}

onMounted(() => {
  document.addEventListener('pointerdown', onOutside)
  window.addEventListener('resize', place)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onOutside)
  window.removeEventListener('resize', place)
})
</script>

<template>
  <div ref="root" class="relative ml-auto shrink-0" @focusout="onFocusOut">
    <UiButton
      :id="`${id}-button`" :aria-controls="`${id}-menu`" :aria-expanded="open" aria-haspopup="menu"
      :disabled="!!busy" :loading="['recalc', 'toggle', 'delete'].includes(busy)"
      @click="open ? close(true) : show()" @keydown.down.prevent="show()" @keydown.up.prevent="show(true)"
    >
      Действия
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" class="size-4" aria-hidden="true">
        <path d="m4 6 4 4 4-4" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </UiButton>
    <div
      v-if="open" :id="`${id}-menu`" ref="menu" role="menu" :aria-labelledby="`${id}-button`"
      class="absolute right-0 z-20 grid w-52 max-w-[calc(100vw-2rem)] gap-0.5 overflow-y-auto rounded-card border border-line bg-surface p-1 shadow-lg"
      :class="above ? 'bottom-full mb-1' : 'top-full mt-1'" :style="{ maxHeight: `${maxHeight}px` }"
      @keydown.esc.stop.prevent="close(true)" @keydown.down.prevent="move($event, 1)" @keydown.up.prevent="move($event, -1)"
      @keydown.home.prevent="items()[0]?.focus()" @keydown.end.prevent="items().at(-1)?.focus()"
    >
      <button type="button" role="menuitem" tabindex="-1" :class="itemClass" @click="choose('qr')"><UiIcon name="qr-code" />QR-код для входа</button>
      <a :href="exportUrl" role="menuitem" tabindex="-1" :class="itemClass" @click="close(true)"><UiIcon name="download" />Скачать Excel</a>
      <button type="button" role="menuitem" tabindex="-1" :class="itemClass" @click="choose('recalculate')"><UiIcon name="refresh" />Пересчитать</button>
      <button type="button" role="menuitem" tabindex="-1" :class="itemClass" @click="choose('editors')"><UiIcon name="pencil" />Редакторы выдачи</button>
      <button type="button" role="menuitem" tabindex="-1" :class="itemClass" @click="choose('toggle')">
        {{ active ? 'Закрыть выдачу' : 'Открыть снова' }}
      </button>
      <div role="separator" class="my-0.5 border-t border-line" />
      <button type="button" role="menuitem" tabindex="-1" :class="[itemClass, 'text-red-700 hover:bg-red-50!']" @click="choose('delete')">
        Удалить выдачу
      </button>
    </div>
  </div>
</template>
