import { useContext, useState } from 'react';
import { AuthContext } from '../../../contexts/AuthContext';
import { login as apiLogin } from '../../../api/auth';

export function useLoginForm() {
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const { login } = useContext(AuthContext);

  const handleLogin = async (username: string, password: string) => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await apiLogin(username.trim(), password);
      await login({
        token: data.access_token,
        tier: data.subscription_tier,
        user: {
          username: username.trim(),
          name: data.name,
          restaurant_id: data.restaurant_id,
          employee_id: data.employee_id,
          role_id: data.role_id,
        },
        preferences: { theme: 'light', auto_logout_minutes: 30, ...data.preferences },
      });
      return { success: true };
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Login failed';
      setErrorMsg(message);
      return { success: false, error: message };
    } finally {
      setLoading(false);
    }
  };
  return { handleLogin, loading, errorMsg };
}
