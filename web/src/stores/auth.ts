import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  clearAuthStorage,
  http,
  ROLE_KEY,
  TOKEN_KEY,
  USER_ID_KEY,
  USER_KEY,
} from "@/api/http";

export type UserRole = "admin" | "user";

export interface SessionUser {
  id: number;
  username: string;
  role: UserRole;
  created_at?: string;
}

interface AuthResponse {
  access_token: string;
  token_type: string;
  user: SessionUser;
}

function readStoredUserId(): number | null {
  const raw = localStorage.getItem(USER_ID_KEY);
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) ? parsed : null;
}

export const useAuthStore = defineStore("auth", () => {
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || "");
  const username = ref<string>(localStorage.getItem(USER_KEY) || "");
  const role = ref<UserRole | "">(
    (localStorage.getItem(ROLE_KEY) as UserRole | null) || ""
  );
  const userId = ref<number | null>(readStoredUserId());
  const profileLoaded = ref(false);

  const isAuthenticated = computed(() => Boolean(token.value));
  const isAdmin = computed(() => role.value === "admin");

  function applyUser(user: SessionUser) {
    username.value = user.username;
    role.value = user.role;
    userId.value = user.id;
    localStorage.setItem(USER_KEY, user.username);
    localStorage.setItem(ROLE_KEY, user.role);
    localStorage.setItem(USER_ID_KEY, String(user.id));
  }

  function applySession(data: AuthResponse) {
    token.value = data.access_token;
    localStorage.setItem(TOKEN_KEY, data.access_token);
    applyUser(data.user);
    profileLoaded.value = true;
  }

  async function login(user: string, password: string) {
    const { data } = await http.post<AuthResponse>("/auth/login", {
      username: user,
      password,
    });
    applySession(data);
  }

  async function register(user: string, password: string) {
    const { data } = await http.post<AuthResponse>("/auth/register", {
      username: user,
      password,
    });
    applySession(data);
  }

  async function fetchMe(): Promise<SessionUser> {
    const { data } = await http.get<SessionUser>("/auth/me");
    applyUser(data);
    profileLoaded.value = true;
    return data;
  }

  function logout() {
    token.value = "";
    username.value = "";
    role.value = "";
    userId.value = null;
    profileLoaded.value = false;
    clearAuthStorage();
  }

  return {
    token,
    username,
    role,
    userId,
    profileLoaded,
    isAuthenticated,
    isAdmin,
    login,
    register,
    fetchMe,
    logout,
  };
});
