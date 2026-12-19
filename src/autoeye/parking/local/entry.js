import { createApp } from 'vue';
import { createPinia } from 'pinia';
import Workspace from './Workspace.vue';
createApp(Workspace).use(createPinia()).mount('#app');
