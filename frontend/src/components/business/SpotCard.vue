<template>
  <!-- 点位卡片 — 仿 FoodCard single mode，朱红匾额风格 -->
  <article
    v-if="spot"
    class="spot-card"
    @click="$emit('click', spot)"
  >
    <!-- 门匾 -->
    <div class="spot-card__plaque">
      <span class="spot-card__plaque-label">{{ spot.category || '特色点位' }}</span>
    </div>

    <div class="spot-card__image">
      <img v-if="spot.image_url" :src="spot.image_url" :alt="spot.name" loading="lazy" />
      <span v-else class="spot-card__placeholder"><JourneyMark name="pin" /></span>
    </div>

    <div class="spot-card__body">
      <h3 class="spot-card__name">{{ spot.name }}</h3>
      <p v-if="spot.description" class="spot-card__desc">
        {{ spot.description.slice(0, 80) }}{{ spot.description.length > 80 ? '...' : '' }}
      </p>
    </div>
  </article>
</template>

<script setup>
defineProps({
  spot: { type: Object, default: null },
})

defineEmits(['click'])
</script>

<style scoped>
.spot-card {
  position: relative;
  background: var(--bg-surface, #fff);
  border-radius: var(--radius-lg, 12px);
  overflow: hidden;
  box-shadow: var(--shadow-card, 0 2px 12px rgba(0,0,0,0.08));
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}
.spot-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--shadow-hover, 0 8px 24px rgba(0,0,0,0.12));
}

/* 门匾 — 朱红条幅 */
.spot-card__plaque {
  position: absolute;
  top: 12px;
  left: 0;
  z-index: 2;
  background: var(--brand-red, #c0392b);
  color: #fae8b0;
  padding: 3px 14px 3px 10px;
  border-radius: 0 4px 4px 0;
  font-size: var(--fs-xs, 12px);
  font-family: "STKaiti", "KaiTi", "楷体", serif;
  letter-spacing: 0.05em;
}

.spot-card__image {
  width: 100%;
  height: 200px;
  overflow: hidden;
  background: var(--surface, #f0f0f0);
}
.spot-card__image img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.4s;
}
.spot-card:hover .spot-card__image img {
  transform: scale(1.05);
}

.spot-card__placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  font-size: 48px;
  background: var(--surface, #f0f0f0);
}

.spot-card__body {
  padding: var(--space-md, 16px);
}

.spot-card__name {
  font-size: var(--fs-lg, 18px);
  color: var(--ink, #333);
  margin: 0 0 var(--space-xs, 8px);
  font-family: "STKaiti", "KaiTi", "楷体", "Noto Serif SC", serif;
}

.spot-card__desc {
  font-size: var(--fs-sm, 14px);
  color: var(--muted, #888);
  margin: 0;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
