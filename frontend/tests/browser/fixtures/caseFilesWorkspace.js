import { createApp, h } from 'vue';
import { createPinia } from 'pinia';
import { createMemoryHistory, createRouter, RouterView } from 'vue-router';
import { VApp } from 'vuetify/components';
import vuetify from '../../../src/plugins/vuetify.js';
import { resetApiSession } from '../../../src/api/session.js';
import CaseFilesWorkspace from '../../../src/views/CaseFilesWorkspace.vue';
import '../../../src/theme/theme.css';
import '../../../src/theme/searchbar.css';
import '../../../src/theme/listHeader.css';
import '../../../src/theme/lists.css';

export async function mountCaseFiles() {
  resetApiSession('case-files-browser-test');
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/dossiers/:fileId?', name: 'case-files', component: CaseFilesWorkspace },
  ] });
  const app = createApp({ render: () => h(VApp, { class: 'papermind-app' }, { default: () => h(RouterView) }) });
  app.use(createPinia()).use(vuetify).use(router);
  await router.push({ name: 'case-files' });
  app.mount('#app');
}
