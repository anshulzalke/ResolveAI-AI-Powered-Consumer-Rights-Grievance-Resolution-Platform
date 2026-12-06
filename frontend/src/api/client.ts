import axios, { AxiosError } from "axios";
import type { ProblemDetail } from "../types/resolveai";

export const TOKEN_STORAGE_KEY = "resolveai_token";
export const USER_STORAGE_KEY = "resolveai_user";

const baseURL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8080/api";

export const apiClient = axios.create({
  baseURL,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ProblemDetail>) => {
    const status = error.response?.status;
    const requestUrl = error.config?.url ?? "";
    const isAuthRequest =
      requestUrl.includes("/auth/login") || requestUrl.includes("/auth/register");

    if (status === 401 && !isAuthRequest) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      localStorage.removeItem(USER_STORAGE_KEY);
      if (window.location.pathname !== "/login") {
        window.location.replace("/login");
      }
    }

    return Promise.reject(error);
  }
);

export function extractApiError(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error.message : fallback;
  }

  const data = error.response?.data as ProblemDetail | undefined;
  if (data) {
    if (data.errors && Object.keys(data.errors).length > 0) {
      const firstFieldErr = Object.values(data.errors)[0];
      return data.detail ? `${data.detail}: ${firstFieldErr}` : firstFieldErr;
    }
    if (data.detail) {
      return data.detail;
    }
    if (data.title) {
      return data.title;
    }
  }

  if (error.response?.status === 429) {
    return "Rate limit reached (15 AI requests/minute). Please wait a moment and try again.";
  }

  return error.message || fallback;
}
