<template>
  <div class="xinqi-list-page">
    <div class="content-box">
      <BackButton />
      <!-- 页面标题 -->
      <div class="page-hero journey-section-cover">
        <div class="journey-section-copy">
          <h1 class="display-text--section">新溪街道</h1>
          <p>位于汕头市龙湖区，新津河沿线特色点位，感受乡村振兴新风貌</p>
          <div class="section-divider section-divider--left"></div>
        </div>
        <div aria-hidden="true" class="journey-section-photo xinqi-bg"></div>
      </div>

      <!-- 分类筛选 -->
      <div class="category-bar">
        <button
          :class="['tea-pill', { active: !activeCategory }]"
          @click="activeCategory = ''; fetchSpots()"
        >
          全部
        </button>
        <button
          v-for="cat in categoryOptions"
          :key="cat"
          :class="['tea-pill', { active: activeCategory === cat }]"
          @click="activeCategory = cat; fetchSpots()"
        >
          {{ cat }}
        </button>
      </div>

      <!-- 加载中 -->
      <LoadingSkeleton v-if="loading" type="card" :count="4" />

      <!-- 空状态 -->
      <EmptyState v-else-if="!loading && spots.length === 0" description="暂无特色点位数据" />

      <!-- 卡片瀑布流 -->
      <div v-else class="masonry-container">
        <SpotCard
          v-for="spot in spots"
          :key="spot.id"
          :spot="spot"
          @click="$router.push(`/xinqi/${spot.id}`)"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { xinqiApi } from '@/api/xinqi'
import SpotCard from '@/components/business/SpotCard.vue'
import LoadingSkeleton from '@/components/common/LoadingSkeleton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import BackButton from '@/components/common/BackButton.vue'

let abortController = null
const loading = ref(true)
const spots = ref([])
const activeCategory = ref('')

const categoryOptions = ['乡村旅游', '农旅综合体', '农业合作社', '文化中心', '餐饮休闲']

async function fetchSpots() {
  loading.value = true
  try {
    const params = {}
    if (activeCategory.value) params.category = activeCategory.value
    const data = await xinqiApi.list(params, abortController?.signal)
    spots.value = data.items || []
  } catch {
    spots.value = []
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  abortController = new AbortController()
  fetchSpots()
})

onUnmounted(() => {
  abortController?.abort()
})
</script>

<style scoped>
.xinqi-list-page {
  position: relative;
  z-index: 1;
  min-height: 100vh;
}

.xinqi-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  background: url('/uploads/images/xinqi/北中种养农民专业合作社/01.jpg') center/cover no-repeat;
}

.content-box {
  margin: 50px 100px;
  padding: var(--space-2xl) var(--space-md);
  background: rgba(255, 255, 255, 0.45);
  border-radius: var(--radius-lg);
  backdrop-filter: blur(4px);
}

.page-hero {
  text-align: left;
  padding: var(--space-2xl) 0;
}

.page-hero h1 {
  font-size: 64px;
  color: var(--ink);
  margin: 0 0 var(--space-sm);
}

.page-hero p {
  color: var(--muted);
  font-size: 1.5rem;
  margin: 0 0 var(--space-md);
}

.category-bar {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
  margin-bottom: var(--space-xl);
  padding: var(--space-md) var(--space-lg);
  background: var(--bg-surface-alt);
  border-radius: var(--radius-lg);
}

@media (max-width: 639px) {
  .content-box {
    margin: 16px 12px;
    padding: var(--space-lg) var(--space-sm);
  }
  .page-hero h1 {
    font-size: 32px;
  }
}
</style>
