import { useContext, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Bell, LogOut, Menu } from 'lucide-react';
import { AuthContext } from '../contexts/AuthContext';
import useDemoMode from '../hooks/useDemoMode';
import useSharedDemoUpdates from '../hooks/useSharedDemoUpdates';
import useAlertCount from '../hooks/useAlertCount';
import { sidebarDataByTier } from '../routes/sidebarData';
import { Button, ModalDialog, Notice, SelectField } from '../ui/controls';
import Sidebar from './Sidebar';
import styles from './Shell.module.css';

export default function Layout({
  children,
  tier,
}: {
  children: React.ReactNode;
  tier: string | null;
}) {
  const { user, preferences, setPreferences, logout } = useContext(AuthContext);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const demo = useDemoMode();
  const { count, loading } = useAlertCount();
  const location = useLocation();
  const navigate = useNavigate();
  const updatesPaused = useSharedDemoUpdates(user?.demo_visitor === true, location.pathname);
  const currentPage =
    sidebarDataByTier.full
      .flatMap(section => section.children)
      .find(item => item.path === location.pathname)?.name || 'Workspace';
  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#workspace-content">
        Skip to content
      </a>
      <aside className={styles.desktopNav}>
        <Sidebar tier={tier} />
      </aside>
      <div className={styles.main}>
        <header className={styles.topbar}>
          <div className={styles.context}>
            <div className={styles.menuButton}>
              <Button
                variant="ghost"
                iconOnly
                aria-label="open drawer"
                onPress={() => setSidebarOpen(true)}
              >
                <Menu aria-hidden="true" />
              </Button>
            </div>
            <div className={styles.contextText}>
              <span className={styles.overline}>Restaurant workspace</span>
              <strong>{currentPage}</strong>
            </div>
          </div>
          <div className={styles.headerActions}>
            <span className={styles.operator}>{user?.name || 'Operator'}</span>
            <div className={styles.themeField}>
              <SelectField
                label="Appearance"
                value={preferences.theme}
                onChange={value =>
                  setPreferences({ ...preferences, theme: value as typeof preferences.theme })
                }
                options={[
                  { id: 'dark', label: 'Dark' },
                  { id: 'light', label: 'Light' },
                  { id: 'system', label: 'System' },
                ]}
              />
            </div>
            <Button
              variant="ghost"
              iconOnly
              aria-label={loading ? 'Alerts loading' : `Alerts, ${count} active`}
              onPress={() => navigate('/dashboard/alerts')}
            >
              <Bell aria-hidden="true" />
              {count > 0 && <span className={styles.count}>{count > 99 ? '99+' : count}</span>}
            </Button>
            <Button
              variant="ghost"
              iconOnly
              aria-label="Logout"
              onPress={() => {
                void logout();
              }}
            >
              <LogOut aria-hidden="true" />
            </Button>
          </div>
        </header>
        <main id="workspace-content" tabIndex={-1} className={styles.content}>
          {(demo || user?.demo_visitor === true) && (
            <Notice tone="warning">
              {user?.demo_visitor === true
                ? `Shared demo · Everyone sees changes. Data resets daily; logout does not undo edits. ${updatesPaused ? 'Updates paused while you have unsaved edits.' : 'Other visitors’ changes update automatically.'}`
                : 'Demo workspace · Synthetic data refreshes daily. Changes to operational data are temporary.'}
            </Notice>
          )}
          {user?.demo_visitor === true && /^\/(admin|settings)(\/|$)/.test(location.pathname) && (
            <Notice>
              Accounts, integrations and restaurant configuration are read-only in this shared demo.
            </Notice>
          )}
          {children}
        </main>
        <footer className={styles.footer}>
          <span>PrepIQ · Built for the daily operation</span>
          <Link to="/settings/account-settings">Account settings</Link>
        </footer>
      </div>
      <ModalDialog open={sidebarOpen} onClose={() => setSidebarOpen(false)} title="Navigation">
        <Sidebar
          tier={tier}
          onNavigate={() => setSidebarOpen(false)}
          navigationLabel="Mobile navigation"
        />
      </ModalDialog>
    </div>
  );
}
