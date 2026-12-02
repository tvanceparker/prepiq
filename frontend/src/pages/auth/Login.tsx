import { useContext, useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useLoginForm } from './hooks/useLoginForm';
import { AuthContext } from '../../contexts/AuthContext';
import { Button, Field, Notice } from '../../ui/controls';
import { workspaceStyles as s } from '../../ui/workspace';
import styles from './Login.module.css';

export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const { handleLogin, loading, errorMsg } = useLoginForm();
  const { token } = useContext(AuthContext);
  const location = useLocation();
  const navigate = useNavigate();
  const from = (
    location.state as { from?: { pathname?: string; search?: string; hash?: string } } | null
  )?.from;
  const pathname = from?.pathname;
  const destination =
    pathname?.startsWith('/') && !pathname.startsWith('//') && pathname !== '/login'
      ? `${pathname}${from?.search ?? ''}${from?.hash ?? ''}`
      : '/dashboard/daily-overview';
  useEffect(() => {
    if (token) navigate(destination, { replace: true });
  }, [token, destination, navigate]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!loading) void handleLogin(username, password);
  };
  return (
    <main className={styles.page}>
      <section className={`${styles.card} ${s.stack}`} aria-labelledby="login-title">
        <span className={s.eyebrow}>PrepIQ · Operations console</span>
        <h1 id="login-title">Login to PrepIQ</h1>
        <p className={s.muted}>Your restaurant, ready for the day.</p>
        <form onSubmit={submit} className={s.stack} aria-busy={loading}>
          <Field
            label="Username"
            required
            autoComplete="username"
            value={username}
            onChange={e => setUsername(e.target.value)}
            disabled={loading}
          />
          <Field
            label="Password"
            required
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            disabled={loading}
          />
          {errorMsg && <Notice tone="error">{errorMsg}</Notice>}
          <Button type="submit" variant="primary" pending={loading}>
            Login
          </Button>
        </form>
        <Link to="/demo">Try the shared demo</Link>
      </section>
    </main>
  );
}
