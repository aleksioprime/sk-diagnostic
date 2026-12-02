<script setup>
import { UiBadge, UiTable } from 'sk-ui'

defineProps({ data: { type: Object, required: true } })

const LEVEL_TONES = { high: 'brand', medium: 'neutral', low: 'warning' }
const columns = [
  { key: 'title', label: 'Шкала', primary: true },
  { key: 'value', label: 'Баллы' },
  { key: 'level', label: 'Уровень по нормам' },
]
</script>

<template>
  <div class="grid gap-4">
    <dl class="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div class="rounded-control bg-canvas p-3">
        <dt class="text-xs text-ink-muted">Уровень мотивации</dt>
        <dd class="text-2xl font-bold">{{ data.result.level }}</dd>
      </div>
      <div class="rounded-control bg-canvas p-3">
        <dt class="text-xs text-ink-muted">Суммарный балл</dt>
        <dd class="text-2xl font-bold tabular-nums">{{ data.result.total_score }}</dd>
      </div>
      <div class="rounded-control bg-canvas p-3">
        <dt class="text-xs text-ink-muted">Возраст</dt>
        <dd class="text-2xl font-bold tabular-nums">{{ data.student.age }}</dd>
      </div>
      <div class="rounded-control bg-canvas p-3">
        <dt class="text-xs text-ink-muted">Пол</dt>
        <dd class="text-lg font-semibold">{{ data.student.gender_label }}</dd>
      </div>
    </dl>
    <div>
      <h3 class="font-semibold">Описание уровня</h3>
      <p class="mt-1">{{ data.result.level_description }}</p>
    </div>
    <div>
      <h3 class="font-semibold">Интерпретация</h3>
      <p class="mt-1">{{ data.result.interpretation }}</p>
    </div>
    <UiTable label="Шкалы мотивации" :columns="columns" :rows="data.scales ?? []" row-key="code">
      <template #cell-value="{ row: scale }"><span class="tabular-nums">{{ scale.value }}</span></template>
      <template #cell-level="{ row: scale }">
        <UiBadge :tone="LEVEL_TONES[scale.level]">{{ scale.level_label }}</UiBadge>
      </template>
    </UiTable>
  </div>
</template>
