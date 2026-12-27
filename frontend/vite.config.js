import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import ElementPlus from 'unplugin-element-plus/vite'

export default defineConfig({
  plugins: [
    vue(),
    // Element Plus 按需导入 — 组件 + 样式自动导入
    Components({
      resolvers: [ElementPlusResolver({ importStyle: 'css' })],
    }),
    // Element Plus 组件样式按需导入（message/notification 等 API 调用样式）
    ElementPlus({ useSource: false }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api/v1': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/uploads': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    target: 'es2020',
    cssCodeSplit: true,
    minify: 'terser',
    terserOptions: {
      compress: {
        drop_console: true,
        drop_debugger: true,
      },
    },
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules')) {
            // echarts 独立（~600KB，变更频率低）
            if (id.includes('echarts') || id.includes('zrender'))
              return 'echarts'
            // axios 独立（~30KB，几乎不变）
            if (id.includes('axios'))
              return 'axios'
            // vue + element-plus 合并（避免 element-plus → vue 跨 chunk 循环依赖）
            if (id.includes('vue') || id.includes('vue-router') || id.includes('pinia') || id.includes('element-plus'))
              return 'vue-vendor'
            return 'vendor'
          }
        },
      },
    },
    chunkSizeWarningLimit: 500,
  },
})
