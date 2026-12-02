import React, { useContext } from 'react';
import { useLocation } from 'react-router-dom';
import Layout from './components/Layout';
import AppRoutes from './routes/AppRoutes';
import { AuthContext } from './contexts/AuthContext';
import type { AuthContextType } from './interfaces/auth';
import { Notice } from './ui/controls';
import GlobalSnackbar from './components/GlobalSnackbar';

export default function App(): JSX.Element {
  const { user, tier, loading } = useContext(AuthContext) as AuthContextType;
  const location = useLocation();

  const showShell = Boolean(user) && !['/login', '/demo'].includes(location.pathname);

  if (loading) {
    return (
      <main>
        <Notice>Loading user data…</Notice>
      </main>
    );
  }

  return (
    <>
      {showShell ? (
        <Layout tier={tier}>
          <AppRoutes />
        </Layout>
      ) : (
        <AppRoutes />
      )}
      <GlobalSnackbar />
    </>
  );
}
