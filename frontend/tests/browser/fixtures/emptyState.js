import { createApp, h } from 'vue';
import { VApp } from 'vuetify/components';
import vuetify from '../../../src/plugins/vuetify.js';
import PmEmptyState from '../../../src/components/PmEmptyState.vue';
import '../../../src/theme/theme.css';

export function mount(props, appClass = '') {
  createApp({ render: () => h(VApp, { class: ['papermind-app', appClass] }, { default: () =>
    h('div', { style: 'width:370px;height:300px' }, [h(PmEmptyState, { icon: 'mdi-tray-arrow-down', title: 'Leer', ...props })]) }),
  }).use(vuetify).mount('#app');
}
