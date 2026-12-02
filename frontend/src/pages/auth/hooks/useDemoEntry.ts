import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AuthContext } from '../../../contexts/AuthContext';
import { enterDemo } from '../../../api/auth';

export default function useDemoEntry() {
  const { user, loading, login, logout } = useContext(AuthContext);
  const navigate = useNavigate();
  const started = useRef(false);
  const active = useRef(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  const enter = useCallback(async () => {
    started.current = true;
    setPending(true);
    setError('');
    try {
      if (user) await logout();
      if (!active.current) return;
      const data = await enterDemo();
      if (!active.current) return;
      await login({
        token: data.access_token,
        tier: data.subscription_tier,
        user: {
          name: data.name,
          restaurant_id: data.restaurant_id,
          employee_id: data.employee_id,
          role_id: data.role_id,
          demo_visitor: true,
        },
        preferences: { theme: 'dark', auto_logout_minutes: 30, ...data.preferences },
      });
      navigate('/dashboard/daily-overview', { replace: true });
    } catch {
      if (active.current) setError('The demo is temporarily unavailable. Please try again.');
    } finally {
      if (active.current) setPending(false);
    }
  }, [user, logout, login, navigate]);
  useEffect(() => {
    if (loading) return;
    if (user?.demo_visitor === true) navigate('/dashboard/daily-overview', { replace: true });
    else if (!user && !started.current) void enter();
  }, [loading, user, enter, navigate]);
  return {
    pending: pending || loading,
    error,
    enter,
    requiresSwitch: Boolean(user && !user.demo_visitor),
  };
}
