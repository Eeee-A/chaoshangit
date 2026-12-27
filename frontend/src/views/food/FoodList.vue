<template>
  <div class="food-list-page">
    <div class="content-box">
      <BackButton />
    <!-- 页面标题 · 不对称左对齐 -->
    <div class="page-hero journey-section-cover">
      <div class="journey-section-copy">
        <h1 class="display-text--section">潮汕美食</h1>
        <p>从街头小吃到老字号，品味最地道的潮汕味道</p>
        <div class="section-divider section-divider--left"></div>
      </div>
      <div aria-hidden="true" class="journey-section-photo food-bg"></div>
    </div>

    <!-- 分类筛选 — 茶渍按钮 -->
    <div class="category-bar">
      <button
        :class="['tea-pill', { active: !activeCategory }]"
        @click="activeCategory = null; applyFilters()"
      >
        全部
      </button>
      <button
        v-for="cat in categories"
        :key="cat.id"
        :class="['tea-pill', { active: activeCategory === cat.id }]"
        @click="activeCategory = cat.id; applyFilters()"
      >
        {{ cat.name }}
      </button>
    </div>

    <!-- 工具栏 -->
    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="搜索美食..."
        :prefix-icon="Search"
        clearable
        class="search-input"
        @keyup.enter="applyFilters"
        @clear="applyFilters"
      />
      <div class="toolbar-actions">
        <el-select v-model="foodType" placeholder="类型" clearable style="width:120px" @change="applyFilters">
          <el-option label="菜品" value="dish" />
          <el-option label="店铺" value="shop" />
        </el-select>
        <SortDropdown v-model="sort" :options="sortOptions" @change="applyFilters" />
      </div>
    </div>

    <!-- 加载中 -->
    <LoadingSkeleton v-if="loading" type="card" :count="8" />

    <!-- 空状态 -->
    <EmptyState v-else-if="!loading && foods.length === 0" description="暂无美食数据" />

    <!-- 美食瀑布流 — 韩信点兵 -->
    <div v-else class="masonry-container">
      <FoodCard
        v-for="food in foods"
        :key="food.id"
        :food="food"
        :is-favorited="!!favoritedMap[food.id]"
        @click="$router.push(`/foods/${food.id}`)"
        @favorite="handleFavorite(food)"
      />
    </div>

    <!-- 分页 -->
    <Pagination
      v-model:page="page"
      :total="total"
      :page-size="pageSize"
      @change="fetchFoods"
    />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { foodApi } from '@/api/food'
import { userApi } from '@/api/user'
import { useUserStore } from '@/stores/user'
const userStore = useUserStore()
const getFoods = foodApi.list.bind(foodApi)
const getFoodCategories = foodApi.categories.bind(foodApi)
const addFavorite = userApi.addFavorite.bind(userApi)
const removeFavorite = userApi.removeFavorite.bind(userApi)
const checkFavorite = userApi.checkFavorite.bind(userApi)
import FoodCard from '@/components/business/FoodCard.vue'
import LoadingSkeleton from '@/components/common/LoadingSkeleton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import Pagination from '@/components/common/Pagination.vue'
import SortDropdown from '@/components/common/SortDropdown.vue'
import BackButton from '@/components/common/BackButton.vue'

let abortController = null
const loading = ref(true)
const foods = ref([])
const categories = ref([])
const activeCategory = ref(null)
const keyword = ref('')
const foodType = ref('')
const sort = ref('view_count')
const page = ref(1)
const pageSize = 15
const total = ref(0)

const sortOptions = [
  { label: '最热门', value: 'view_count' },
  { label: '最新', value: 'created_at' },
  { label: '价格', value: 'price_range' },
]

function applyFilters() {
  page.value = 1
  fetchFoods()
}

async function fetchFoods() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize,
      sort: sort.value,
    }
    if (activeCategory.value) params.category_id = activeCategory.value
    if (keyword.value) params.keyword = keyword.value
    if (foodType.value) params.type = foodType.value

    const data = await getFoods(params, abortController?.signal)
    foods.value = data.items || []
    total.value = data.total || 0
    // 批量加载收藏状态（已登录用户）
    await loadFavoriteStatus()
  } catch {
    foods.value = []
  } finally {
    loading.value = false
  }
}

const favoritedMap = ref({})

async function loadFavoriteStatus() {
  if (!userStore.isLoggedIn) return
  try {
    const data = await userApi.getFavorites({ item_type: 'food', page_size: 100 })
    const items = data.items || data || []
    for (const fav of items) {
      favoritedMap.value[fav.item_id] = { favoriteId: fav.id }
    }
  } catch { /* 静默失败，不影响主流程 */ }
}

async function handleFavorite(food) {
  try {
    const state = favoritedMap.value[food.id]
    if (state) {
      // 已收藏 → 取消
      await removeFavorite(state.favoriteId)
      favoritedMap.value[food.id] = null
      ElMessage.success('已取消收藏')
    } else if (state === null) {
      // 已知未收藏 → 添加
      const res = await addFavorite({ item_type: 'food', item_id: food.id })
      favoritedMap.value[food.id] = { favoriteId: res.id }
      ElMessage.success('已收藏')
    } else {
      // 未知状态 → 先检查
      const check = await checkFavorite({ item_type: 'food', item_id: food.id })
      if (check.is_favorited) {
        await removeFavorite(check.favorite_id)
        favoritedMap.value[food.id] = null
        ElMessage.success('已取消收藏')
      } else {
        const res = await addFavorite({ item_type: 'food', item_id: food.id })
        favoritedMap.value[food.id] = { favoriteId: res.id }
        ElMessage.success('已收藏')
      }
    }
  } catch (e) {
    ElMessage.error(e.message || '操作失败')
  }
}

async function fetchCategories() {
  try {
    const data = await getFoodCategories(abortController?.signal)
    categories.value = data || []
  } catch { /* 静默失败 */ }
}

onMounted(() => {
  abortController = new AbortController()
  fetchCategories()
  fetchFoods()
})

onUnmounted(() => {
  abortController?.abort()
})
</script>

<style scoped>
.food-list-page {
  position: relative;
  z-index: 1;
  min-height: 100vh;
}

.food-bg {
  position: fixed;
  inset: 0;
  z-index: 0;
  background: url('/images/美食bg.jpg') center/cover no-repeat;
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

.toolbar {
  display: flex;
  gap: var(--space-md);
  margin-bottom: var(--space-xl);
}

.search-input {
  flex: 1;
  max-width: 360px;
}

.toolbar-actions {
  display: flex;
  gap: var(--space-sm);
  margin-left: auto;
}

/* Masonry is provided by global .masonry-container */

@media (max-width: 639px) {
  .content-box {
    margin: 16px 12px;
    padding: var(--space-lg) var(--space-sm);
  }
  .page-hero h1 {
    font-size: 32px;
  }
  .toolbar {
    flex-direction: column;
  }
  .search-input {
    max-width: none;
  }
  .toolbar-actions {
    margin-left: 0;
  }
}
</style>
