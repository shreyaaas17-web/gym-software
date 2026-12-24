import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  build: {
    outDir: "../frontend/dist3d",
    emptyOutDir: true,
    assetsInlineLimit: 0,
    rollupOptions: {
      input: "src/main.js",
      output: {
        entryFileNames: "impulso3d.bundle.js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name][extname]",
      },
    },
  },
});
