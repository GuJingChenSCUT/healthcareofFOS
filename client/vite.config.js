import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  define:{ 'process.env.NODE_ENV':JSON.stringify('production') },
  build: {
    outDir:'../backend/ui/generated',
    emptyOutDir:true,
    target:'es2022',
    cssMinify:false, minify:'esbuild',
    lib: { entry:'src/main.js', formats:['iife'], name:'BedsideFlow',
           fileName:()=> 'flow.js', cssFileName:'flow' },
    rollupOptions: { treeshake:{moduleSideEffects:'no-external'} },
  },
})
