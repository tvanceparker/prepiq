import { BASE_URL } from './config';

const pendingLogouts = new Set<Promise<void>>();
const LOGOUT_TIMEOUT_MS = 15_000;

interface LoginResponse {
  access_token: string;
  restaurant_id: number;
  subscription_tier: string;
  name: string;
  employee_id: number;
  role_id?: number | null;
  preferences: Record<string, any>;
  expires_in: number;
}

export const login = async (username: string, password: string): Promise<LoginResponse> => {
  // A late logout response clears the shared refresh cookie. Finish it before
  // requesting a new login, including any logout registered while we waited.
  while (pendingLogouts.size) await Promise.all([...pendingLogouts]);
  const formData = new URLSearchParams();
  formData.append('username', username);
  formData.append('password', password);

  let res: Response;
  try {
    res = await fetch(`${BASE_URL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      credentials: 'include',
      body: formData.toString(),
    });
  } catch (networkErr: any) {
    throw new Error(
      `Network error connecting to backend at ${BASE_URL}: ${networkErr?.message || networkErr}`
    );
  }

  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`Login failed: ${res.status} ${errText}`);
  }

  const data = await res.json();
  if (!data.access_token) throw new Error('Login did not return an access token');

  return {
    access_token: data.access_token,
    restaurant_id: data.restaurant_id,
    subscription_tier: data.subscription_tier,
    name: data.name,
    employee_id: data.employee_id,
    role_id: data.role_id,
    preferences: data.preferences || {},
    expires_in: data.expires_in || 2592000, // Default to 30 days if missing
  };
};

export const logout = (token: string): Promise<void> => {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), LOGOUT_TIMEOUT_MS);
  const request = (async () => {
    try {
      const res = await fetch(`${BASE_URL}/auth/logout`, {
        method: 'POST',
        credentials: 'include',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        signal: controller.signal,
      });

      if (!res.ok) {
        console.warn(`Logout API failed: ${res.status}`);
      }
    } catch (err) {
      console.warn('Logout request failed:', err);
    } finally {
      clearTimeout(timeout);
    }
  })();
  pendingLogouts.add(request);
  void request.finally(() => pendingLogouts.delete(request));
  return request;
};
