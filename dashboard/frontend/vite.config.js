import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
    plugins: [react()],

    server: {
        port: 3001,
        open: true, // Auto opens the browser when you start vite
        strictPort: true, // ensures it fails if port is taken
        proxy: {
            // FIX: Removed the 'rewrite' line.
            // This now correctly forwards /api/health -> http://127.0.0.1:8002/api/health
            '/api': {
                target: 'http://127.0.0.1:8002',
                changeOrigin: true,
            },
            // FIX: Changed path to /api/ws and removed 'rewrite'.
            // This now correctly forwards /api/ws/alerts -> ws://127.0.0.1:8002/api/ws/alerts
            '/api/ws': {
                target: 'ws://127.0.0.1:8002',
                ws: true,
            },
        },
        historyApiFallback: true, // ensures React Router routes resolve correctly
    },

    preview: {
        port: 4173, // optional (used for build preview)
        strictPort: true,
    },

    build: {
        outDir: 'build',
        sourcemap: false,
        rollupOptions: {
            output: {
                manualChunks: {
                    'react-vendor': ['react', 'react-dom', 'react-router-dom'],
                    charts: ['recharts'],
                },
            },
        },
    },
})