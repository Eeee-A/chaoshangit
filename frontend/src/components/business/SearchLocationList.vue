<template>
  <div v-if="locations.length > 0" class="search-location-list">
    <div class="list-header">
      <span class="list-title">已搜索地点</span>
      <span class="list-count">{{ activatedCount }}/{{ locations.length }} 已激活</span>
    </div>
    <div class="list-body">
      <div
        v-for="(loc, index) in locations"
        :key="loc.id"
        :class="['location-row', { 'location-row--active': loc.activated }]"
        @click="$emit('toggle', index)"
      >
        <!-- 激活状态图标 -->
        <span class="loc-icon" :style="{ color: loc.activated ? '#28C76F' : '#F56C6C' }">
          {{ loc.activated ? '●' : '●' }}
        </span>

        <!-- 名称（长名截断） -->
        <span class="loc-name" :title="loc.name">
          {{ truncateName(loc.name) }}
        </span>

        <!-- 跨区域警告角标 -->
        <el-tooltip
          v-if="loc.outOfRegion && loc.activated && loc.reason"
          :content="'用户原因：' + loc.reason"
          placement="top"
        >
          <span class="loc-warning"><JourneyMark name="alert" /></span>
        </el-tooltip>
        <el-tooltip
          v-else-if="loc.outOfRegion && loc.activated"
          content="该地点超出潮汕区域"
          placement="top"
        >
          <span class="loc-warning"><JourneyMark name="alert" /></span>
        </el-tooltip>

        <!-- 删除按钮 -->
        <button
          class="loc-delete"
          @click.stop="$emit('delete', index)"
          title="删除此地"
        >
          <el-icon :size="14"><Close /></el-icon>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Close } from '@element-plus/icons-vue'

const props = defineProps({
  locations: {
    type: Array,
    required: true,
  },
})

defineEmits(['toggle', 'delete'])

const activatedCount = computed(() => props.locations.filter((l) => l.activated).length)

function truncateName(name) {
  if (!name) return ''
  return name.length > 10 ? name.slice(0, 8) + '…' : name
}
</script>

<style scoped>
.search-location-list {
  position: absolute;
  top: 16px;
  right: 16px;
  z-index: 120;
  width: 280px;
  max-height: 40vh;
  display: flex;
  flex-direction: column;
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-radius: 12px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.12);
  overflow: hidden;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 14px;
  border-bottom: 1px solid rgba(0, 0, 0, 0.06);
  flex-shrink: 0;
}

.list-title {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
}

.list-count {
  font-size: 0.72rem;
  color: var(--muted, #999);
}

.list-body {
  overflow-y: auto;
  flex: 1;
  padding: 4px 0;
}

.location-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  cursor: pointer;
  transition: background 0.15s;
}

.location-row:hover {
  background: rgba(0, 0, 0, 0.03);
}

.location-row--active {
  background: rgba(40, 199, 111, 0.06);
}

.location-row--active:hover {
  background: rgba(40, 199, 111, 0.1);
}

.loc-icon {
  font-size: 14px;
  flex-shrink: 0;
  line-height: 1;
}

.loc-name {
  flex: 1;
  font-size: 0.85rem;
  color: var(--ink, #1a1a1a);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.loc-warning {
  font-size: 12px;
  flex-shrink: 0;
}

.loc-delete {
  flex-shrink: 0;
  width: 26px;
  height: 26px;
  border: none;
  background: transparent;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--muted, #999);
  transition: all 0.15s;
}

.loc-delete:hover {
  background: rgba(245, 108, 108, 0.1);
  color: #f56c6c;
}

@media (max-width: 767px) {
  .search-location-list {
    /* 下移让出左上 MapSearch 搜索框，避免重叠；整体缩小 */
    top: 72px;
    right: 12px;
    width: min(220px, calc(100vw - 24px));
    max-height: 32vh;
  }
  .list-header {
    padding: 8px 10px;
  }
  .list-title {
    font-size: 0.78rem;
  }
  .location-row {
    padding: 7px 10px;
    gap: 6px;
  }
  .loc-name {
    font-size: 0.78rem;
  }
  .loc-delete {
    width: 22px;
    height: 22px;
  }
}
</style>
