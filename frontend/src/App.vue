<template>
  <el-config-provider :locale="zhCn">
    <div id="chaoshan-app" :class="{ 'no-header-footer': hideLayout, 'journey-ui': !isAdminRoute }">
      <AppHeader v-if="!isAdminRoute" @toggle-search="searchVisible = true" />
      <main class="main-content" :data-chapter="route.path.split('/')[1] || 'home'">
        <router-view v-slot="{ Component }">
          <transition :appear="!isAdminRoute" :name="isAdminRoute ? 'page-fade' : 'journey-page'" :mode="isAdminRoute ? 'out-in' : undefined">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
      <AppFooter v-if="!hideLayout && !isAdminRoute" />
      <!-- 全局组件 -->
      <ChatWidget v-if="!isAdminRoute && route.path !== '/chat'" />
      <SearchOverlay v-model="searchVisible" />
    </div>
  </el-config-provider>
</template>

<script setup>
import { LYH_useFolio } from './composables/LYH_useFolio.js'
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import AppHeader from '@/components/layout/AppHeader.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import ChatWidget from '@/components/business/ChatWidget.vue'
import SearchOverlay from '@/components/common/SearchOverlay.vue'

const route = useRoute()
LYH_useFolio()

const searchVisible = ref(false)

const isAdminRoute = computed(() => route.meta.requiresAdmin === true)
const hideLayout = computed(() => isAdminRoute.value || Boolean(route.meta.fullMap))
watch(isAdminRoute, (LYH_admin) => document.body.classList.toggle('journey-user', !LYH_admin), {
  immediate: true,
  flush: 'sync',
})
onBeforeUnmount(() => document.body.classList.remove('journey-user'))
</script>

<style src="./assets/styles/journey.css"></style>
<style src="./assets/styles/LYH_folio.css"></style>
<style src="./assets/styles/LYH_fieldnotes.css"></style>
<style src="./assets/styles/LYH_typeset.css"></style>

<style>
#chaoshan-app {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.main-content {
  flex: 1;
  width: 100%;
  margin: 0;
  padding: 0 var(--space-sm);
  background: var(--bg-page);
}

#chaoshan-app.no-header-footer .main-content {
  max-width: none;
  padding: 0;
}

.page-fade-enter-active,
.page-fade-leave-active {
  transition: opacity 0.2s ease;
}

.page-fade-enter-from,
.page-fade-leave-to {
  opacity: 0;
}

</style>
