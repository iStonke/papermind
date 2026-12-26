import { createApp, h } from 'vue';
import { createPinia } from 'pinia';
import PasskeysView from '../../../src/components/account/PasskeysView.vue';
import vuetify from '../../../src/plugins/vuetify.js';
import '../../../src/theme/theme.css';

export function mountPasskeys() {
  createApp({ render: () => h('div', { class: 'v-theme--light', style: 'padding:24px' }, [h(PasskeysView)]) })
    .use(createPinia()).use(vuetify).mount('#app');
}
