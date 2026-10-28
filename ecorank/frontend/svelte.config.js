import nodeAdapter from '@sveltejs/adapter-node';
import vercelAdapter from '@sveltejs/adapter-vercel';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

const useNodeAdapter = process.platform === 'win32' && process.env.SVELTE_ADAPTER !== 'vercel';

/** @type {import('@sveltejs/kit').Config} */
const config = {
    preprocess: vitePreprocess(),
    kit: {
        adapter: useNodeAdapter
            ? nodeAdapter()
            : vercelAdapter({ runtime: 'nodejs20.x' }),
        alias: {
            $components: 'src/components',
            $services: 'src/services'
        }
    }
};

export default config;