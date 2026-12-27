<template>
  <svg class="journey-mark" aria-hidden="true" focusable="false" fill="none" stroke="currentColor"
    stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">
    <use :href="LYH_journeyMarkHref(name)" />
  </svg>
</template>

<script setup>
import { LYH_journeyMarkHref } from '@/utils/journeyMarks'

defineProps({ name: { type: String, required: true } })
</script>
