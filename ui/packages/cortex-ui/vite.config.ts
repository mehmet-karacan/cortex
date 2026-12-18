import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({root:'examples',base:'./',plugins:[react()],build:{outDir:'../demo-dist',emptyOutDir:true},server:{host:'127.0.0.1'}});
