import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import type { AuthTokenResponse } from '@/types/auth';

const API_BASE_URL = (import.meta.env.VITE_API_URL || '/api/v1').replace(/\/+$/, '');
const REQUEST_TIMEOUT_MS = 45000;

export function formatApiError(err: unknown, fallback: string): string {
  const axiosErr = err as AxiosError<{
    message?: string;
    detail?: string | Array<{ msg?: string }>;
  }>;
  const serverMessage = axiosErr.response?.data?.message;
  if (typeof serverMessage === 'string' && serverMessage.trim()) {
    return serverMessage;
  }
  const serverDetail = axiosErr.response?.data?.detail;
  if (typeof serverDetail === 'string' && serverDetail.trim()) {
    return serverDetail;
  }
  if (Array.isArray(serverDetail) && serverDetail.length > 0 && serverDetail[0]?.msg) {
    return serverDetail[0].msg;
  }
  if (axiosErr.code === 'ECONNABORTED' || axiosErr.code === 'ETIMEDOUT') {
    return 'The server took too long to respond. If it is waking up, please wait a moment and try again.';
  }
  if (axiosErr.isAxiosError && !axiosErr.response) {
    return 'Unable to reach the server. Please check your internet connection and verify the API URL and CORS configuration.';
  }
  return fallback;
}

// In-memory token store (never persisted to localStorage)
let inMemoryAccessToken: string | null = null;
let inMemoryCsrfToken: string | null = null;
let sessionExpiredHandler: (() => void) | null = null;
let refreshPromise: Promise<AuthTokenResponse | null> | null = null;

export function setAuthTokens(accessToken: string | null, csrfToken: string | null = null) {
  inMemoryAccessToken = accessToken;
  if (csrfToken !== null) {
    inMemoryCsrfToken = csrfToken;
  } else if (accessToken === null) {
    inMemoryCsrfToken = null;
  }
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function getCsrfToken(): string | null {
  if (inMemoryCsrfToken) {
    return inMemoryCsrfToken;
  }
  if (typeof document === 'undefined') {
    return null;
  }
  const match = document.cookie
    .split('; ')
    .find((row) => row.startsWith('mealpass_csrf_token='));
  return match ? decodeURIComponent(match.split('=')[1]) : null;
}

export function registerSessionExpiredHandler(handler: (() => void) | null) {
  sessionExpiredHandler = handler;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: REQUEST_TIMEOUT_MS,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

const AUTH_SKIP_REFRESH_PATHS = [
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/password-reset/request',
  '/auth/password-reset/confirm',
];

export async function attemptTokenRefresh(): Promise<AuthTokenResponse | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const csrf = getCsrfToken();
      if (!csrf) {
        return null;
      }
      const response = await axios.post<AuthTokenResponse>(
        `${API_BASE_URL}/auth/refresh`,
        {},
        {
          timeout: REQUEST_TIMEOUT_MS,
          withCredentials: true,
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': csrf,
          },
        }
      );
      setAuthTokens(response.data.access_token, response.data.csrf_token);
      return response.data;
    } catch {
      setAuthTokens(null, null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

apiClient.interceptors.request.use(
  (config) => {
    if (inMemoryAccessToken && config.headers) {
      config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
    }
    const url = config.url || '';
    if (url.includes('/auth/refresh') || url.includes('/auth/logout')) {
      const csrf = getCsrfToken();
      if (csrf && config.headers) {
        config.headers['X-CSRF-Token'] = csrf;
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as RetryableRequestConfig | undefined;
    const status = error.response?.status;
    const url = originalRequest?.url || '';

    const shouldAttemptRefresh =
      status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !AUTH_SKIP_REFRESH_PATHS.some((path) => url.includes(path));

    if (shouldAttemptRefresh) {
      originalRequest._retry = true;
      const refreshed = await attemptTokenRefresh();
      if (refreshed?.access_token) {
        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${refreshed.access_token}`;
        }
        return apiClient(originalRequest);
      }
      if (sessionExpiredHandler) {
        sessionExpiredHandler();
      }
    }

    return Promise.reject(error);
  }
);
