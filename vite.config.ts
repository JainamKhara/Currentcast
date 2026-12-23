import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({ root:'frontend', base:'/research/', plugins:[react()], build:{outDir:'../static/research',emptyOutDir:true} });
