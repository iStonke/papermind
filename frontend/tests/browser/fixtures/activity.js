import { createApp, h } from 'vue';
import { createPinia } from 'pinia';
import ActivityIndicator from '../../../src/components/ActivityIndicator.vue';
import vuetify from '../../../src/plugins/vuetify.js';
export function mountActivity(theme = 'light') {
  vuetify.theme.global.name.value = theme;
  createApp({ render: () => h(ActivityIndicator) }).use(createPinia()).use(vuetify).mount('#app');
}
