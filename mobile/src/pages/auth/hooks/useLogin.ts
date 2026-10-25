import { useContext, useState } from 'react';
import { login as apiLogin } from '../../../api/auth';
import { AuthContext } from '../../../contexts/AuthContext';

export function useLogin() {
  const { login } = useContext(AuthContext);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleLogin = async (username: string, password: string) => {
    setLoading(true);
    setError('');
    try {
      const normUser = username.trim();
      const normPass = password; // do not trim or alter password to preserve exact characters
      const data = await apiLogin(normUser, normPass);
      await login({
        token: data.access_token,
        tier: data.subscription_tier,
        user: {
          username: normUser,
          name: data.name,
          restaurant_id: data.restaurant_id,
          employee_id: data.employee_id,
          role_id: data.role_id ?? undefined,
        },
        preferences: {
          theme: ['light', 'dark', 'system'].includes(data.preferences?.theme)
            ? data.preferences.theme
            : 'light',
          auto_logout_minutes: Number(data.preferences?.auto_logout_minutes) || 30,
        },
      });
      return true;
    } catch (e: any) {
      setError(e.message || 'Login failed');
      return false;
    } finally {
      setLoading(false);
    }
  };

  return { handleLogin, loading, error, setError };
}
