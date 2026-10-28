import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';

export default defineConfig({
    plugins: [
        tailwindcss(),
        sveltekit() as any
    ],
    resolve: {
        alias: {
            '$components': resolve('./src/components'),
            '$services': resolve('./src/services'),
        }
    }
});