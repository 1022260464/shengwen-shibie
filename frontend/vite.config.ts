import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': 'http://192.168.2.113:8787',
      '/health': 'http://192.168.2.113:8787',
      '/media': 'http://192.168.2.113:8787',
    },
  },
})
