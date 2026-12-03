import axios from "axios";

export const TOKEN_KEY = "monkeyhub_token";
export const USER_KEY = "monkeyhub_user";
export const ROLE_KEY = "monkeyhub_role";
export const USER_ID_KEY = "monkeyhub_user_id";

export function clearAuthStorage() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(ROLE_KEY);
  localStorage.removeItem(USER_ID_KEY);
}

export const http = axios.create({
  baseURL: "/api",
  timeout: 20000,
});

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (resp) => resp,
  (error) => {
    if (error?.response?.status === 401 && window.location.pathname !== "/login") {
      clearAuthStorage();
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);
