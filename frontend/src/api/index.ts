import axios, { AxiosHeaders, CanceledError, type InternalAxiosRequestConfig } from 'axios';
import { BASE_URL } from './config';
import {
  expireAuthSession,
  getAccessToken,
  getSessionVersion,
  getSessionId,
  getStoredAuthSession,
  storeRefreshedToken,
} from './session';

interface SessionRequest extends InternalAxiosRequestConfig {
  _retry?: boolean;
  _sessionVersion?: number;
  _sessionId?: string | null;
  _sessionToken?: string | null;
}

const api = axios.create({ baseURL: BASE_URL, withCredentials: true });
let refresh: { version: number; id: string | null; promise: Promise<string | null> } | null = null;

function isAuthEndpoint(url = '') {
  return /\/auth\/(login|demo|refresh|logout)(?:[/?#]|$)/.test(url);
}

function refreshAccessToken(version: number, id: string | null): Promise<string | null> {
  if (refresh?.version === version && refresh.id === id) return refresh.promise;
  const promise = axios
    .post<{ access_token: string }>(`${BASE_URL}/auth/refresh`, {}, { withCredentials: true })
    .then(response => {
      const token = response.data.access_token;
      return typeof token === 'string' && token && storeRefreshedToken(token, version, id)
        ? token
        : null;
    })
    .catch(() => null)
    .finally(() => {
      if (refresh?.promise === promise) refresh = null;
    });
  refresh = { version, id, promise };
  return promise;
}

function sessionChanged(config: SessionRequest) {
  return config._sessionVersion !== getSessionVersion() || config._sessionId !== getSessionId();
}

api.interceptors.request.use((config: SessionRequest) => {
  // Read token and identity together; never replace a retry's original account binding.
  const session = getStoredAuthSession();
  const version = getSessionVersion();
  if (
    config._sessionVersion !== undefined &&
    (config._sessionVersion !== version || config._sessionId !== session.id)
  ) {
    throw new CanceledError('The authenticated session changed');
  }
  config._sessionVersion = version;
  config._sessionId = session.id;
  config._sessionToken = session.token;
  if (config._sessionToken && !isAuthEndpoint(config.url)) {
    config.headers.set('Authorization', `Bearer ${config._sessionToken}`);
  } else {
    config.headers.delete('Authorization');
  }
  return config;
});

api.interceptors.response.use(
  response => {
    const config = response.config as SessionRequest;
    if (sessionChanged(config)) {
      throw new CanceledError('The authenticated session changed');
    }
    return response;
  },
  async error => {
    const config = error.config as SessionRequest | undefined;
    if (!config) return Promise.reject(error);
    if (sessionChanged(config)) {
      return Promise.reject(new CanceledError('The authenticated session changed'));
    }
    if (error.response?.status !== 401 || isAuthEndpoint(config.url) || !config._sessionToken) {
      return Promise.reject(error);
    }
    if (config._retry) {
      expireAuthSession(config._sessionVersion!, config._sessionId ?? null);
      return Promise.reject(error);
    }
    config._retry = true;
    // Another request may already have completed refresh before this 401 arrived.
    const currentToken = getAccessToken();
    const token =
      currentToken !== config._sessionToken
        ? currentToken
        : await refreshAccessToken(config._sessionVersion!, config._sessionId ?? null);
    if (!token) {
      expireAuthSession(config._sessionVersion!, config._sessionId ?? null);
      return Promise.reject(error);
    }
    config.headers = AxiosHeaders.from(config.headers);
    config.headers.set('Authorization', `Bearer ${token}`);
    return api(config);
  }
);

export const get = async <T>(endpoint: string): Promise<T> => (await api.get<T>(endpoint)).data;
export const post = async <T>(endpoint: string, data?: unknown): Promise<T> =>
  (await api.post<T>(endpoint, data)).data;
export const put = async <T>(endpoint: string, data?: unknown): Promise<T> =>
  (await api.put<T>(endpoint, data)).data;
export const patch = async <T>(endpoint: string, data?: unknown): Promise<T> =>
  (await api.patch<T>(endpoint, data)).data;
export const del = async <T>(endpoint: string): Promise<T> => (await api.delete<T>(endpoint)).data;

export { api };
