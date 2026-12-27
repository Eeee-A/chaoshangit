<template>
  <div class="community-page">
    <div class="community-content">
    <BackButton />
    <header class="LYH_mast LYH_paper">
      <div>
        <small>潮汕旅行志　·　街巷来信</small><h1>街坊手记</h1>

      </div>
      <el-button type="primary" :icon="Edit" @click="$router.push('/community/create')">
        发布动态
      </el-button>
    </header>
    <div class="LYH_news"><section>

    <!-- 分类 + 排序 -->
    <div class="feed-toolbar">
      <div class="type-tabs" aria-label="手记分类" role="group" :style="{ '--pos': postTypes.findIndex(LYH_t => LYH_t.value === activeType) }">
        <button
          v-for="t in postTypes"
          :key="t.value" :aria-pressed="activeType === t.value"
          :class="['tea-pill', { active: activeType === t.value }]"
          @click="activeType !== t.value && LYH_changeType(t.value)"
        >{{ t.label }}</button>
      </div>
      <small class="LYH_num" aria-live="polite">{{ loading ? '读取中' : LYH_failure ? '读取失败' : total + ' 篇' }}</small>
      <SortDropdown v-model="sort" :options="sortOptions" width="150px" @change="applyFilters" />
    </div>

    <!-- 加载 -->
    <LoadingSkeleton v-if="loading" type="card" :count="4" />

    <el-result v-else-if="LYH_failure" title="来信读取失败"><template #extra><el-button @click="fetchPosts">重试</el-button></template></el-result>
    <EmptyState v-else-if="!loading && posts.length === 0" description="暂无动态，快来发布第一条吧！">
      <template #action>
        <el-button type="primary" @click="$router.push('/community/create')">发布动态</el-button>
      </template>
    </EmptyState>

    <!-- 社区动态列表 -->
    <div v-else class="post-grid">
      <PostCard
        v-for="post in posts"
        :key="post.id"
        :post="post" role="link" tabindex="0" @keydown.enter.self="goDetail(post.id)"
        @click="goDetail"
      />
    </div>

    <!-- 分页 -->
    <Pagination
      v-model:page="page"
      :total="total"
      :page-size="pageSize"
      @change="fetchPosts"
    />
    </section>
    <aside class="LYH_note">
      <small>写作笺　/　潮汕印象</small>
      <h2>从哪里写起？</h2>
      <div><button v-for="(LYH_pick, LYH_i) in LYH_prompts" :key="LYH_pick.title"
        :aria-pressed="LYH_prompt === LYH_i" @click="LYH_prompt = LYH_i">{{ LYH_pick.title }}</button></div>
      <p :key="LYH_prompt">{{ LYH_prompts[LYH_prompt].text }}</p>
      <router-link :to="{ path: '/community/create', query: { prompt: LYH_prompt } }">用这个题目写一篇　↗</router-link>
    </aside></div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { Edit } from '@element-plus/icons-vue'
import { communityApi } from '@/api/community'
const getPosts = communityApi.posts.bind(communityApi)
import LoadingSkeleton from '@/components/common/LoadingSkeleton.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import PostCard from '@/components/business/PostCard.vue'
import Pagination from '@/components/common/Pagination.vue'
import SortDropdown from '@/components/common/SortDropdown.vue'
import BackButton from '@/components/common/BackButton.vue'

import { LYH_prompts } from './LYH_prompts'
const LYH_prompt = ref(0)
const LYH_failure = ref(false)
const router = useRouter()

let abortController = null
const loading = ref(true)
const posts = ref([])
const activeType = ref('')
const sort = ref('created_at')
const page = ref(1)
const pageSize = 20
const total = ref(0)

const postTypes = [
  { value: '', label: '全部' },
  { value: 'recommend', label: '推荐' },
  { value: 'challenge', label: '挑战' },
  { value: 'social', label: '社交' },
  { value: 'study', label: '文化' },
]

const sortOptions = [
  { label: '最新', value: 'created_at' },
  { label: '最热', value: 'like_count' },
  { label: '最多评论', value: 'comment_count' },
]

function LYH_changeType(LYH_value) {
  activeType.value = LYH_value
  applyFilters()
}
function applyFilters() {
  page.value = 1
  fetchPosts()
}

function goDetail(postId) {
  router.push(`/community/post/${postId}`)
}

async function fetchPosts() {
  abortController?.abort()
  const LYH_request = new AbortController()
  abortController = LYH_request
  LYH_failure.value = false
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize, sort: sort.value }
    if (activeType.value) params.post_type = activeType.value

    const data = await getPosts(params, LYH_request.signal)
    if (LYH_request.signal.aborted) return
    posts.value = data.items || []
    total.value = data.total || 0
  } catch {
    if (LYH_request.signal.aborted) return
    LYH_failure.value = true
    total.value = 0
    posts.value = []
  } finally {
    if (!LYH_request.signal.aborted) loading.value = false
  }
}

onMounted(fetchPosts)

onUnmounted(() => {
  abortController?.abort()
})
</script>

<style scoped>
.community-page {
  position: relative;
  z-index: 1;
  min-height: 100vh;
}

.community-content {
  max-width: 800px;
  margin: 0 auto;
  padding: var(--space-2xl) var(--space-md);
  background: rgba(255, 255, 255, 0.5);
  border-radius: var(--radius-lg);
  backdrop-filter: blur(6px);
  margin-top: 50px;
  margin-bottom: 50px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-xl);
}

.page-header h1 { font-size: var(--fs-2xl); color: var(--ink); margin: 0 0 var(--space-xs); }
.page-header p { color: var(--muted); margin: 0 0 var(--space-md); font-size: var(--fs-sm); }

.feed-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-xl);
  padding: var(--space-md) var(--space-lg);
  background: var(--bg-surface-alt);
  border-radius: var(--radius-lg);
}

.type-tabs { display: flex; gap: var(--space-sm); }

.post-grid {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

@media (max-width: 640px) {
  .community-content {
    margin: 16px 12px;
    padding: var(--space-lg) var(--space-sm);
  }
  .page-header { flex-direction: column; gap: var(--space-md); align-items: flex-start; }
  .feed-toolbar { flex-direction: column; gap: var(--space-md); align-items: flex-start; }
  .type-tabs { flex-wrap: wrap; }
}
</style>
