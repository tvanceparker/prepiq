import AsyncStorage from '@react-native-async-storage/async-storage';
import axios, { InternalAxiosRequestConfig } from 'axios';
import { getAuthSessionVersion, handleUnauthorizedSession } from './authSession';
import { BASE_URL } from './config';

const client = axios.create({
  baseURL: BASE_URL,
  timeout: 15000,
  withCredentials: true,
});

type SessionRequestConfig = InternalAxiosRequestConfig & {
  _retry?: boolean;
  _sessionVersion?: number;
};
let refresh: { version: number; promise: Promise<string | null> } | null = null;

async function refreshAccessToken(version: number): Promise<string | null> {
  try {
    const response = await axios.post(
      `${BASE_URL}/auth/refresh`,
      {},
      {
        withCredentials: true,
        timeout: 15000,
      }
    );

    const nextToken = response.data?.access_token as string | undefined;
    if (!nextToken || version !== getAuthSessionVersion()) {
      return null;
    }

    await AsyncStorage.setItem('token', nextToken);
    return version === getAuthSessionVersion() ? nextToken : null;
  } catch {
    return null;
  }
}

client.interceptors.request.use(async cfg => {
  const request = cfg as SessionRequestConfig;
  request._sessionVersion ??= getAuthSessionVersion();
  try {
    const token = await AsyncStorage.getItem('token');
    if (token) {
      cfg.headers.Authorization = `Bearer ${token}`;
    }
  } catch (e) {
    // noop
  }
  if (request._sessionVersion !== getAuthSessionVersion()) {
    throw new axios.CanceledError('The signed-in account changed');
  }
  return cfg;
});

client.interceptors.response.use(
  response => {
    const version = (response.config as SessionRequestConfig)._sessionVersion;
    if (version !== getAuthSessionVersion()) {
      throw new axios.CanceledError('The signed-in account changed');
    }
    return response;
  },
  async error => {
    const originalRequest = error.config as SessionRequestConfig | undefined;
    const requestUrl = originalRequest?.url ?? '';

    if (!originalRequest || error.response?.status !== 401) {
      return Promise.reject(error);
    }
    const version = originalRequest._sessionVersion;
    if (version !== getAuthSessionVersion()) return Promise.reject(error);

    if (
      requestUrl.includes('/auth/login') ||
      requestUrl.includes('/auth/refresh') ||
      requestUrl.includes('/auth/logout')
    ) {
      return Promise.reject(error);
    }
    if (originalRequest._retry) {
      await handleUnauthorizedSession(version);
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    if (!refresh || refresh.version !== version) {
      const currentRefresh = { version, promise: refreshAccessToken(version) };
      refresh = currentRefresh;
      void currentRefresh.promise.finally(() => {
        if (refresh === currentRefresh) refresh = null;
      });
    }

    const refreshedToken = await refresh.promise;

    if (!refreshedToken) {
      await handleUnauthorizedSession(version);
      return Promise.reject(error);
    }

    originalRequest.headers = originalRequest.headers || {};
    originalRequest.headers.Authorization = `Bearer ${refreshedToken}`;
    return client(originalRequest);
  }
);

export default client;
