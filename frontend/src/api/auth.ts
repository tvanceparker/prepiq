import axios from 'axios';
import { BASE_URL } from './config';
import { api, get } from './index';
import type { LoginResponse, MeResponse } from '../interfaces/auth';

const pendingLogouts = new Set<Promise<void>>();

export async function enterDemo(): Promise<LoginResponse> {
  while (pendingLogouts.size) await Promise.all([...pendingLogouts]);
  return (await api.post<LoginResponse>('/auth/demo')).data;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  // Logout responses clear HttpOnly cookies; finish them before a new login sets its cookie.
  while (pendingLogouts.size) await Promise.all([...pendingLogouts]);
  const form = new URLSearchParams({ username, password });
  return (
    await api.post<LoginResponse>('/auth/login', form, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
  ).data;
}

/** Use captured credentials; logout must never refresh or restore a session. */
export function logout(token: string | null): Promise<void> {
  if (!token) return Promise.resolve();
  const request = axios
    .post(
      `${BASE_URL}/auth/logout`,
      {},
      {
        headers: { Authorization: `Bearer ${token}` },
        withCredentials: true,
        timeout: 15000,
      }
    )
    .then(() => {})
    .catch(() => {})
    .finally(() => pendingLogouts.delete(request));
  pendingLogouts.add(request);
  return request;
}

export const me = () => get<MeResponse>('/auth/me');
