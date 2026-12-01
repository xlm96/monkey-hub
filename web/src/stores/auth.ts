import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { http, TOKEN_KEY, USER_KEY } from "@/api/http";

export const useAuthStore = defineStore("auth", () => {
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || "");
  const username = ref<string>(localStorage.getItem(USER_KEY) || "");

  const isAuthenticated = computed(() => Boolean(token.value));

  async function login(user: string, password: string) {
    const { data } = await http.post("/auth/login", { username: user, password });
    token.value = data.access_token;
    username.value = data.user?.username || user;
    localStorage.setItem(TOKEN_KEY, token.value);
    localStorage.setItem(USER_KEY, username.value);
  }

  function logout() {
    token.value = "";
    username.value = "";
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  return { token, username, isAuthenticated, login, logout };
});
