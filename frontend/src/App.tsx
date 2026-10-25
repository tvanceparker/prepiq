import React, { useContext } from 'react';
import { useLocation } from 'react-router-dom';
import Layout from './components/Layout';
import AppRoutes from './routes/AppRoutes';
import { AuthContext } from './contexts/AuthContext';
import type { AuthContextType } from './interfaces/auth';
import GlobalSnackbar from './components/GlobalSnackbar';

export default function App(): JSX.Element {
  const { user, tier, loading } = useContext(AuthContext) as AuthContextType;
  const location = useLocation();

  const showShell = Boolean(user) && location.pathname !== '/login';

  if (loading) {
    return (
      <div className="h-screen flex items-center justify-center text-xl">
        🔄 Loading user data...
      </div>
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
