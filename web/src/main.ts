import { createApp } from "vue";
import { createPinia } from "pinia";
import ElementPlus from "element-plus";
import "element-plus/dist/index.css";
import { autoAnimatePlugin } from "@formkit/auto-animate/vue";

/* Self-hosted type — zero external CDN requests at runtime. */
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans/latin-700.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "@fontsource/jetbrains-mono/latin-500.css";
import "@fontsource/jetbrains-mono/latin-600.css";

import App from "./App.vue";
import router from "./router";
import { applyTheme, readStoredTheme } from "./stores/theme";
import "./styles/tokens.css";
import "./styles/element-plus.css";
import "./styles/motion.css";

/* Apply the persisted theme before first paint to avoid a flash. */
applyTheme(readStoredTheme());

const app = createApp(App);

app.use(createPinia());
app.use(router);
app.use(ElementPlus);
app.use(autoAnimatePlugin);
app.mount("#app");
