import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { evobuddyDevBridge } from './dev-bridge.js';

// base "./" is required: the host serves the app under a capability path
// /t/<token>/plugins/<id>/ and every subresource must stay relative.
// evobuddyDevBridge is apply:'serve', so `npm run build` output stays host-only.
export default defineConfig({
  plugins: [react(), evobuddyDevBridge()],
  base: './',
  build: { outDir: 'dist', emptyOutDir: true },
});
