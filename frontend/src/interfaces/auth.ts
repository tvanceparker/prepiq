// src/interfaces/auth.ts

export type ThemeMode = 'light' | 'dark';

export interface Preferences {
  theme: ThemeMode | 'system';
  auto_logout_minutes: number;
}

export interface UserInfo {
  user_id?: number;
  email?: string;
  role_id?: number | null;
  name?: string;
  // Extend as needed per backend schemas
  [key: string]: unknown;
}

export interface LoginResponse {
  access_token: string;
  demo_visitor?: boolean;
  restaurant_id: number;
  subscription_tier: string;
  name: string;
  employee_id: number;
  role_id?: number | null;
  preferences: Partial<Preferences>;
  expires_in: number;
}

export interface MeResponse {
  user: UserInfo & {
    user_id: number;
    username: string;
    restaurant_id: number;
    subscription_tier: string;
  };
  permissions: string[];
}

export interface AuthContextType {
  user: UserInfo | null;
  token: string | null;
  tier: string | null;
  loading: boolean;
  preferences: Preferences;
  setPreferences: (prefs: Preferences) => void;
  theme: ThemeMode;
  setTheme: (mode: ThemeMode) => void;
  login: (args: {
    token: string;
    tier: string;
    user: UserInfo;
    preferences?: Preferences;
  }) => Promise<void> | void;
  logout: () => Promise<void> | void;
}
