<template>
  <div class="profile-page">
    <header class="LYH_mast LYH_member"><div><small>潮汕旅行志　·　旅人卷</small><h1>个人中心</h1></div></header>

    <div class="profile-grid">
      <!-- 侧边栏 -->
      <aside class="profile-sidebar">
        <div class="user-card">
          <el-avatar :size="72" :src="user?.avatar_url">
            {{ user?.nickname?.[0] || 'U' }}
          </el-avatar>
          <h2>{{ user?.nickname || '游客' }}</h2>
          <p class="user-phone">{{ maskedEmail }}</p>
          <el-tag :type="personaLabel.type" size="small">
            {{ personaLabel.text }}
          </el-tag>
        </div>

        <nav class="sidebar-nav" aria-label="个人中心栏目" @pointerleave="LYH_near = -1" @focusout="LYH_near = -1">
          <button
            v-for="(tab, LYH_i) in tabs" @pointerenter="LYH_near = LYH_i" @focus="LYH_near = LYH_i"
            :aria-pressed="activeTab === tab.key" :style="{'--zoom': LYH_near < 0 ? 1 : 1 + Math.max(0, 2 - Math.abs(LYH_near - LYH_i)) * 0.11}"
            :key="tab.key"
            :class="['nav-item', { active: activeTab === tab.key }]"
            @click="activeTab = tab.key"
          >
            <el-icon><component :is="tab.icon" /></el-icon>
            <span>{{ tab.label }}</span>
            <el-badge v-if="tab.key === 'favorites' && favorites.length" :value="favorites.length" class="nav-badge" />
          </button>
        </nav>
      </aside>

      <!-- 主内容区 -->
      <main class="profile-main">
        <!-- 编辑资料 -->
        <div v-if="activeTab === 'profile'" class="tab-panel">
          <h3>编辑资料</h3>
          <el-button v-if="LYH_profileError" @click="loadProfile">资料加载失败，点击重试</el-button>
          <div v-else-if="!LYH_saved" role="status">正在读取资料…</div>
          <div v-else class="LYH_passLayout">
          <section class="LYH_pass" @pointermove="LYH_tilt" @pointerleave="LYH_release" aria-label="资料预览">
            <small>潮 汕　/　行 旅 签</small>
            <strong>{{ editForm.nickname || '未填写昵称' }}</strong>
            <span>{{ LYH_personas[editForm.persona_type]?.text }}</span>
            <footer>{{ editForm.interests.join(' · ') || '尚未选择兴趣' }}</footer>
          </section>
          <el-form :model="editForm" label-position="top" class="profile-form" :disabled="saving">
            <el-form-item label="昵称">
              <el-input v-model="editForm.nickname" maxlength="20" />
            </el-form-item>
            <el-form-item label="用户类型">
              <el-select v-model="editForm.persona_type" style="width: 100%">
                <el-option label="游客/旅行者" value="tourist" />
                <el-option label="文化爱好者" value="enthusiast" />
                <el-option label="美食探索者" value="foodie" />
              </el-select>
            </el-form-item>
            <el-form-item label="兴趣偏好">
              <el-checkbox-group v-model="editForm.interests">
                <el-checkbox value="美食">美食</el-checkbox>
                <el-checkbox value="非遗">非遗</el-checkbox>
                <el-checkbox value="民俗">民俗</el-checkbox>
                <el-checkbox value="建筑">建筑</el-checkbox>
                <el-checkbox value="茶道">茶道</el-checkbox>
                <el-checkbox value="自然">自然</el-checkbox>
                <el-checkbox value="历史">历史</el-checkbox>
              </el-checkbox-group>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="saving" :disabled="!LYH_changed || !editForm.nickname.trim()" @click="saveProfile">
                保存修改
              </el-button>
              <span class="LYH_hint">{{ LYH_changed ? '预览中 · 尚未保存' : '行旅签随资料更新' }}</span>
            </el-form-item>
          </el-form>
          </div>
        </div>

        <!-- 我的收藏 -->
        <div v-if="activeTab === 'favorites'" class="tab-panel">
          <h3>我的收藏</h3>
          <div v-if="favorites.length === 0" class="empty-tip">
            <el-icon :size="48" color="var(--muted)"><Star /></el-icon>
            <p>还没有收藏任何内容</p>
            <el-button type="primary" @click="$router.push('/foods')">去探索美食</el-button>
          </div>
          <div v-else class="favorite-list">
            <div
              v-for="fav in favorites"
              :key="fav.id"
              class="fav-item"
              @click="goToFavItem(fav)"
            >
              <el-image
                v-if="fav.detail?.image_url"
                :src="fav.detail.image_url"
                fit="cover"
                class="fav-thumb"
              />
              <div class="fav-info">
                <span class="fav-name">{{ fav.detail?.name || '未知' }}</span>
                <span class="fav-type">{{ itemTypeLabel(fav.item_type) }}</span>
              </div>
              <el-button
                type="danger"
                :icon="Delete"
                circle
                size="small"
                @click.stop="removeFav(fav.id)"
              />
            </div>
          </div>
        </div>

        <!-- 我的动态 -->
        <div v-if="activeTab === 'posts'" class="tab-panel">
          <h3>我的动态</h3>
          <div v-if="posts.length === 0" class="empty-tip">
            <el-icon :size="48" color="var(--muted)"><Tickets /></el-icon>
            <p>还没有发布过动态</p>
            <el-button type="primary" @click="$router.push('/community/create')">去发布</el-button>
          </div>
          <div v-else class="post-list">
            <div v-for="post in posts" :key="post.id" class="post-item">
              <div class="post-info" @click="$router.push(`/community/post/${post.id}`)">
                <h4>{{ post.title }}</h4>
                <div class="post-meta">
                  <el-tag size="small" :type="postTypeTag(post.post_type)">{{ postTypeLabel(post.post_type) }}</el-tag>
                  <span class="post-time">{{ formatTime(post.created_at) }}</span>
                  <span class="post-stats">{{ post.like_count || 0 }} 赞 · {{ post.comment_count || 0 }} 评论</span>
                </div>
              </div>
              <div class="post-actions">
                <el-button size="small" :icon="Edit" @click="openEditDialog(post)">编辑</el-button>
                <el-button size="small" type="danger" :icon="Delete" @click="deletePost(post.id)">删除</el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 修改密码 -->
        <div v-if="activeTab === 'security'" class="tab-panel">
          <h3>修改密码</h3>
          <el-form :model="passwordForm" label-width="100px" class="profile-form">
            <el-form-item label="原密码">
              <el-input v-model="passwordForm.old_password" type="password" show-password />
            </el-form-item>
            <el-form-item label="新密码">
              <el-input v-model="passwordForm.new_password" type="password" show-password />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="changingPwd" @click="changePassword">
                修改密码
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <!-- 行程 -->
        <div v-if="activeTab === 'trips'" class="tab-panel">
          <div class="LYH_myTrips">
            <h3>我的行程</h3>
            <el-input v-if="trips.length" v-model="LYH_filter" clearable placeholder="按标题、编号或日期筛选" aria-label="筛选已加载的行程" />
          </div>
          <p v-if="LYH_tripsLoading" role="status">正在取回路书…</p>
          <el-button v-else-if="LYH_tripsError" @click="loadTrips">加载失败，重新读取</el-button>
          <div v-else-if="trips.length === 0" class="empty-tip">
            <el-icon :size="48" color="var(--muted)"><Guide /></el-icon>
            <p>还没有行程计划</p>
            <el-button type="primary" @click="$router.push('/trip/create')">创建行程</el-button>
          </div>
          <p v-else-if="!LYH_filtered.length" role="status">已加载的行程中没有匹配结果</p>
          <div v-else class="trip-list">
            <div v-for="trip in LYH_filtered" :key="trip.id" class="trip-item">
              <div class="trip-info">
                <small>路书 {{ trip.id }}　{{ trip.created_at?.slice(0,10) }}</small>
                <h4>{{ trip.title }}</h4>
                <p>
                  {{ trip.days }}天 ·
                  <el-tag :type="trip.status === 'draft' ? 'warning' : 'success'" size="small">
                    {{ trip.status === 'draft' ? '草稿' : '已生成' }}
                  </el-tag>
                </p>
              </div>
              <el-button size="small" @click="$router.push(`/trip/${trip.id}`)">查看</el-button>
            </div>
          </div>
        </div>
      </main>
    </div>

    <!-- 编辑动态弹窗 -->
    <el-dialog v-model="editDialogVisible" title="编辑动态" width="620px" destroy-on-close>
      <el-form :model="editForm" label-width="60px">
        <el-form-item label="类型">
          <el-radio-group v-model="editForm.post_type">
            <el-radio-button value="recommend">推荐</el-radio-button>
            <el-radio-button value="challenge">挑战</el-radio-button>
            <el-radio-button value="social">社交</el-radio-button>
            <el-radio-button value="study">文化</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="editForm.title" maxlength="200" show-word-limit />
        </el-form-item>
        <el-form-item label="内容">
          <el-input v-model="editForm.content" type="textarea" :rows="6" maxlength="10000" show-word-limit />
        </el-form-item>
        <el-form-item label="标签">
          <TagInput v-model="editForm.tags" :limit="5" placeholder="输入标签，回车添加" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="saveEdit">保存修改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { User, Star, Lock, Guide, Delete, Tickets, Edit } from '@element-plus/icons-vue'
import { userApi } from '@/api/user'
import { tripApi } from '@/api/trip'
import { communityApi } from '@/api/community'
const getUserProfile = userApi.getProfile.bind(userApi)
const updateUserProfile = userApi.updateProfile.bind(userApi)
const getUserFavorites = userApi.getFavorites.bind(userApi)
const removeFavorite = userApi.removeFavorite.bind(userApi)
const getTripPlans = tripApi.list.bind(tripApi)
import { useUserStore } from '@/stores/user'
import TagInput from '@/components/common/TagInput.vue'

const router = useRouter()
const userStore = useUserStore()

const activeTab = ref('profile')
const saving = ref(false)
const changingPwd = ref(false)
const favorites = ref([])
const trips = ref([])
const posts = ref([])
const postLoading = ref(false)
const editDialogVisible = ref(false)
const editSaving = ref(false)
const editingPostId = ref(null)

const LYH_identity = ref(null)
const user = computed(() => LYH_identity.value || userStore.user)
const LYH_profileError = ref(false)
const LYH_tripsLoading = ref(true)
const LYH_tripsError = ref(false)
const LYH_filter = ref('')
const LYH_filtered = computed(() => trips.value.filter(LYH_trip =>
  [LYH_trip.title, LYH_trip.id, LYH_trip.created_at?.slice(0,10)].join(' ').includes(LYH_filter.value.trim())))
function LYH_syncIdentity(LYH_data) {
  LYH_identity.value = { ...user.value, ...LYH_data }
  if (userStore.user) {
    const { id: LYH_id, nickname: LYH_nickname, avatar_url: LYH_avatar, persona_type: LYH_persona } = LYH_identity.value
    userStore.setAuth(null, { ...userStore.user, id: LYH_id, nickname: LYH_nickname, avatar_url: LYH_avatar, persona_type: LYH_persona })
  }
}
const maskedEmail = computed(() => {
  const email = user.value?.email || ''
  const atIndex = email.indexOf('@')
  if (atIndex > 1) return email[0] + '***' + email.slice(atIndex)
  return email
})

function LYH_release(LYH_event) {
  const LYH_base = LYH_event.currentTarget
  LYH_base.style.removeProperty('--turn')
  LYH_base.style.removeProperty('--pitch')
  LYH_base.style.removeProperty('--shine')
}
function LYH_tilt(LYH_event) {
  if (LYH_event.pointerType !== 'mouse' || matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const LYH_base = LYH_event.currentTarget
  const LYH_box = LYH_base.getBoundingClientRect()
  const LYH_x = (LYH_event.clientX - LYH_box.left) / LYH_box.width
  const LYH_y = (LYH_event.clientY - LYH_box.top) / LYH_box.height
  LYH_base.style.setProperty('--turn', (LYH_x - .5) * 12 + 'deg')
  LYH_base.style.setProperty('--pitch', (.5 - LYH_y) * 9 + 'deg')
  LYH_base.style.setProperty('--shine', LYH_x * 100 + '%')
}
const LYH_near = ref(-1)
const LYH_personas = {
    tourist: { text: '游客/旅行者', type: 'primary' },
    enthusiast: { text: '文化爱好者', type: 'success' },
    foodie: { text: '美食探索者', type: 'warning' },
  }
const personaLabel = computed(() => LYH_personas[user.value?.persona_type] || LYH_personas.tourist)
const LYH_saved = ref('')
const LYH_payload = computed(() => ({
  nickname: editForm.nickname, persona_type: editForm.persona_type, interests: [...editForm.interests]
}))
const LYH_changed = computed(() => LYH_saved.value && JSON.stringify(LYH_payload.value) !== LYH_saved.value)

const tabs = [
  { key: 'profile', label: '编辑资料', icon: User },
  { key: 'favorites', label: '我的收藏', icon: Star },
  { key: 'trips', label: '我的行程', icon: Guide },
  { key: 'posts', label: '我的动态', icon: Tickets },
  { key: 'security', label: '修改密码', icon: Lock },
]

const editForm = reactive({
  nickname: '',
  persona_type: 'tourist',
  interests: [],
})

const passwordForm = reactive({
  old_password: '',
  new_password: '',
})

function itemTypeLabel(type) {
  return { food: '美食', heritage: '非遗', event: '民俗' }[type] || type
}

function goToFavItem(fav) {
  const routes = {
    food: `/foods/${fav.item_id}`,
    heritage: `/heritages/${fav.item_id}`,
    event: `/festival`,
  }
  const path = routes[fav.item_type]
  if (path) router.push(path)
}

async function loadProfile() {
  try {
    const data = await getUserProfile()
    LYH_syncIdentity(data)
    editForm.nickname = data.nickname || ''
    editForm.persona_type = data.persona_type
    editForm.interests = [...(data.interests || [])]
    LYH_saved.value = JSON.stringify(LYH_payload.value)
    LYH_profileError.value = false
    loadMyPosts()
  } catch { LYH_profileError.value = true }
}

async function loadFavorites() {
  try {
    const data = await getUserFavorites({ page_size: 100 })
    favorites.value = data.items || []
  } catch { /* 静默失败 */ }
}

async function loadTrips() {
  LYH_tripsLoading.value = true
  LYH_tripsError.value = false
  try {
    const data = await getTripPlans({ page_size: 100 })
    trips.value = data.items || []
  } catch { LYH_tripsError.value = true }
  finally { LYH_tripsLoading.value = false }
}

async function saveProfile() {
  saving.value = true
  try {
    const LYH_sent = LYH_payload.value
    await updateUserProfile(LYH_sent)
    LYH_saved.value = JSON.stringify(LYH_sent)
    LYH_syncIdentity(LYH_sent)
    ElMessage.success('资料更新成功')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

async function removeFav(id) {
  try {
    await ElMessageBox.confirm('确定取消收藏？', '提示', { type: 'warning' })
    await removeFavorite(id)
    favorites.value = favorites.value.filter(f => f.id !== id)
    ElMessage.success('已取消收藏')
  } catch { /* 取消操作 */ }
}

async function changePassword() {
  if (!passwordForm.old_password || !passwordForm.new_password) {
    return ElMessage.warning('请填写完整')
  }
  if (passwordForm.new_password.length < 6) {
    return ElMessage.warning('新密码至少6位')
  }
  changingPwd.value = true
  try {
    await userApi.changePassword({
      old_password: passwordForm.old_password,
      new_password: passwordForm.new_password,
    })
    ElMessage.success('密码修改成功，请重新登录')
    passwordForm.old_password = ''
    passwordForm.new_password = ''
    userStore.logout()
    router.push('/login')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || e.message || '修改失败')
  } finally {
    changingPwd.value = false
  }
}

// ── 动态管理 ──
function postTypeLabel(type) {
  const map = { recommend: '推荐', challenge: '挑战', social: '社交', study: '文化' }
  return map[type] || type
}

function postTypeTag(type) {
  const map = { recommend: '', challenge: 'warning', social: 'primary', study: 'success' }
  return map[type] || ''
}

function formatTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

async function loadMyPosts() {
  if (!user.value?.id) return
  postLoading.value = true
  try {
    const data = await communityApi.posts({ user_id: user.value.id, page_size: 100 })
    posts.value = data.items || []
  } catch { /* 静默失败 */ }
  finally { postLoading.value = false }
}

function openEditDialog(post) {
  editingPostId.value = post.id
  editForm.title = post.title
  editForm.content = post.content
  editForm.post_type = post.post_type
  editForm.tags = [...(post.tags || [])]
  editForm.images = post.images || []
  editDialogVisible.value = true
}

async function saveEdit() {
  if (!editForm.title.trim() || !editForm.content.trim()) {
    ElMessage.warning('标题和内容不能为空')
    return
  }
  editSaving.value = true
  try {
    await communityApi.update(editingPostId.value, {
      title: editForm.title,
      content: editForm.content,
      post_type: editForm.post_type,
      tags: editForm.tags,
      images: editForm.images,
    })
    ElMessage.success('修改成功')
    editDialogVisible.value = false
    await loadMyPosts()
  } catch (e) {
    ElMessage.error(e.message || '修改失败')
  } finally {
    editSaving.value = false
  }
}

async function deletePost(id) {
  try {
    await ElMessageBox.confirm('确定删除这条动态？删除后不可恢复。', '确认删除', {
      type: 'warning',
      confirmButtonText: '删除',
    })
    await communityApi.delete(id)
    ElMessage.success('已删除')
    await loadMyPosts()
  } catch { /* 取消或不处理 */ }
}

onMounted(() => {
  loadProfile()
  loadFavorites()
  loadTrips()
})
</script>

<style scoped>
.profile-page {
  max-width: 1000px;
  margin: 0 auto;
  padding: var(--space-2xl) var(--space-md);
}

.page-header {
  margin-bottom: var(--space-2xl);
}

.page-header h1 {
  font-size: var(--fs-2xl);
  color: var(--ink);
  margin: 0 0 var(--space-xs);
}

.page-header p {
  color: var(--muted);
  margin: 0;
}

.profile-grid {
  display: grid;
  grid-template-columns: 260px 1fr;
  gap: var(--space-2xl);
}

/* Sidebar */
.profile-sidebar {
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

.user-card {
  background: var(--surface);
  border-radius: 16px;
  padding: var(--space-2xl);
  text-align: center;
  box-shadow: 0 2px 12px oklch(0 0 0 / 0.04);
}

.user-card h2 {
  font-size: var(--fs-lg);
  color: var(--ink);
  margin: var(--space-md) 0 var(--space-xs);
}

.user-phone {
  color: var(--muted);
  font-size: var(--fs-sm);
  margin: 0 0 var(--space-sm);
}

.sidebar-nav {
  background: var(--surface);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 2px 12px oklch(0 0 0 / 0.04);
}

.nav-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  width: 100%;
  padding: var(--space-md) var(--space-lg);
  border: none;
  background: transparent;
  color: var(--ink);
  font-size: var(--fs-base);
  cursor: pointer;
  transition: all 0.2s;
}

.nav-item:hover {
  background: oklch(0.52 0.16 248 / 0.06);
}

.nav-item.active {
  background: oklch(0.52 0.16 248 / 0.1);
  color: var(--primary);
  font-weight: 600;
}

.nav-badge {
  margin-left: auto;
}

/* Main content */
.profile-main {
  background: var(--surface);
  border-radius: 16px;
  padding: var(--space-2xl);
  box-shadow: 0 2px 12px oklch(0 0 0 / 0.04);
}

.tab-panel h3 {
  font-size: var(--fs-lg);
  color: var(--ink);
  margin: 0 0 var(--space-xl);
}

.profile-form {
  max-width: 480px;
}

.empty-tip {
  text-align: center;
  padding: var(--space-3xl) 0;
  color: var(--muted);
}

.empty-tip p {
  margin: var(--space-md) 0;
}

.favorite-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.fav-item {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-md);
  border-radius: 10px;
  cursor: pointer;
  transition: background 0.2s;
}

.fav-item:hover {
  background: oklch(0.52 0.16 248 / 0.04);
}

.fav-thumb {
  width: 56px;
  height: 56px;
  border-radius: 8px;
  flex-shrink: 0;
}

.fav-info {
  flex: 1;
}

.fav-name {
  display: block;
  color: var(--ink);
  font-weight: 500;
}

.fav-type {
  color: var(--muted);
  font-size: var(--fs-sm);
}

.trip-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.trip-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-md) var(--space-lg);
  border-radius: 10px;
  border: 1px solid oklch(0 0 0 / 0.06);
}

.trip-info h4 {
  font-size: var(--fs-base);
  color: var(--ink);
  margin: 0 0 4px;
}

.trip-info p {
  color: var(--muted);
  font-size: var(--fs-sm);
  margin: 0;
}

/* ── 我的动态列表 ── */
.post-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.post-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-md) var(--space-lg);
  border-radius: 10px;
  border: 1px solid oklch(0 0 0 / 0.06);
  transition: background 0.2s;
}

.post-item:hover {
  background: oklch(0.52 0.16 248 / 0.03);
}

.post-info {
  flex: 1;
  min-width: 0;
  cursor: pointer;
}

.post-info h4 {
  font-size: var(--fs-base);
  color: var(--ink);
  margin: 0 0 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.post-meta {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--fs-xs);
  color: var(--muted);
}

.post-stats {
  color: var(--text-tertiary);
}

.post-actions {
  display: flex;
  gap: var(--space-xs);
  flex-shrink: 0;
  margin-left: var(--space-md);
}

@media (max-width: 640px) {
  .post-item {
    flex-direction: column;
    align-items: flex-start;
    gap: var(--space-sm);
  }
  .post-actions {
    margin-left: 0;
    align-self: flex-end;
  }
}

@media (max-width: 768px) {
  .profile-grid {
    grid-template-columns: 1fr;
  }
  .profile-sidebar {
    order: -1;
  }
}
</style>
