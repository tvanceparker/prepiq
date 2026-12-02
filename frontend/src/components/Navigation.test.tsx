import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { AuthContext } from '../contexts/AuthContext';
import type { AuthContextType } from '../interfaces/auth';
import Layout from './Layout';
import Sidebar from './Sidebar';
import TierGatedRoute from './TierGatedRoute';

jest.mock('../hooks/useSharedDemoUpdates', () => ({ __esModule: true, default: () => false }));

jest.mock('../contexts/AuthContext', () => ({
  AuthContext: require('react').createContext(null),
}));
jest.mock('../hooks/useDemoMode', () => ({ __esModule: true, default: () => false }));
jest.mock('../hooks/useAlertCount', () => ({
  __esModule: true,
  default: () => ({ count: 0, loading: false }),
}));

function session(tier: string | null): AuthContextType {
  return {
    user: { name: 'Operator' },
    tier,
    loading: false,
    theme: 'dark',
    preferences: { theme: 'dark', auto_logout_minutes: 30 },
    setPreferences: jest.fn(),
    logout: jest.fn(),
    setTheme: jest.fn(),
  } as unknown as AuthContextType;
}

function Location() {
  return <div data-testid="location">{useLocation().pathname}</div>;
}

test.each(['full', 'pro', 'master'])(
  '%s navigation exposes purchasing and follows the active route',
  tier => {
    const onNavigate = jest.fn();
    render(
      <MemoryRouter>
        <Sidebar tier={tier} onNavigate={onNavigate} />
        <Location />
      </MemoryRouter>
    );
    fireEvent.click(screen.getByRole('button', { name: 'Inventory & Purchasing' }));
    fireEvent.click(screen.getByRole('link', { name: 'Purchase Orders' }));
    expect(screen.getByTestId('location')).toHaveTextContent('/inventory/purchase-orders');
    expect(onNavigate).toHaveBeenCalledTimes(1);
  }
);

test.each(['unexpected', '', null])('unknown tier %s does not expose full navigation', tier => {
  render(
    <MemoryRouter>
      <Sidebar tier={tier} />
    </MemoryRouter>
  );
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
});

test('basic navigation retains planning and settings without full inventory links', () => {
  render(
    <MemoryRouter>
      <Sidebar tier="basic" />
    </MemoryRouter>
  );
  expect(screen.getByRole('button', { name: 'Sales & Forecasting' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Settings' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Inventory & Purchasing' })).not.toBeInTheDocument();
});

test.each(['full', 'pro', 'master'])('full-only routes accept the supported %s alias', tier => {
  render(
    <AuthContext.Provider value={session(tier)}>
      <MemoryRouter initialEntries={['/stock']}>
        <Routes>
          <Route element={<TierGatedRoute requiredTiers={['full']} />}>
            <Route path="/stock" element={<p>Stock movements</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>
  );
  expect(screen.getByText('Stock movements')).toBeInTheDocument();
});

test.each(['basic', 'unexpected', null])(
  'denied tier %s links to the mounted subscription page',
  tier => {
    render(
      <AuthContext.Provider value={session(tier)}>
        <MemoryRouter initialEntries={['/stock']}>
          <Routes>
            <Route element={<TierGatedRoute requiredTiers={['full']} />}>
              <Route path="/stock" element={<p>Stock movements</p>} />
            </Route>
            <Route path="/admin/tenant-info" element={<p>Subscription details</p>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    );
    expect(screen.queryByText('Stock movements')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('link', { name: 'View Subscription' }));
    expect(screen.getByText('Subscription details')).toBeInTheDocument();
  }
);

test('choosing a mobile navigation link closes the drawer', async () => {
  render(
    <AuthContext.Provider value={session('full')}>
      <MemoryRouter>
        <Layout tier="full">
          <Location />
        </Layout>
      </MemoryRouter>
    </AuthContext.Provider>
  );
  fireEvent.click(screen.getByRole('button', { name: 'open drawer' }));
  const navigation = screen.getByRole('navigation', { name: 'Mobile navigation' });
  fireEvent.click(within(navigation).getByRole('button', { name: 'Inventory & Purchasing' }));
  fireEvent.click(within(navigation).getByRole('link', { name: 'Purchase Orders' }));
  expect(screen.getByTestId('location')).toHaveTextContent('/inventory/purchase-orders');
  await waitFor(() =>
    expect(screen.queryByRole('navigation', { name: 'Mobile navigation' })).not.toBeInTheDocument()
  );
});
