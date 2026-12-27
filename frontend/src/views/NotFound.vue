<template>
  <div class="not-found">
    <el-result title="这页不在旅行志里" sub-title="404 · 请检查地址，或回到首页继续逛。">
      <template #icon><JourneyMark name="route" /></template>
      <template #extra>
        <el-button type="primary" @click="$router.push('/')">返回首页</el-button>
      </template>
    </el-result>
  </div>
</template>
<style scoped>
.not-found { display: flex; align-items: center; justify-content: center; min-height: 60vh; }
</style>
