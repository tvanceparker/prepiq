import React, { useContext } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthContext, AuthProvider } from './AuthContext';
import {
  clearAuthSession,
  getSessionId,
  getSessionVersion,
  storeAuthSession,
  storeRefreshedToken,
} from '../api/session';
import { logout as logoutRequest } from '../api/auth';
import type { AuthContextType } from '../interfaces/auth';

jest.mock('../api/auth', () => ({ logout: jest.fn(async () => {}) }));

let auth: AuthContextType;
function Probe() {
  auth = useContext(AuthContext);
  return (
    <output>
      {auth.user ? String(auth.user.restaurant_id) : 'signed out'}:{auth.theme}
    </output>
  );
}
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>
  );
  return client;
}
const user = { restaurant_id: 1, employee_id: 1, name: 'First account' };

beforeEach(() => {
  jest.clearAllMocks();
  localStorage.clear();
  clearAuthSession();
});

test('partial or corrupt stored auth is cleared instead of exposing protected data', () => {
  localStorage.setItem('user', '{"restaurant_id":1,"employee_id":1}');
  localStorage.setItem('tier', 'full');
  mount();
  expect(screen.getByText('signed out:dark')).toBeInTheDocument();
  expect(localStorage.getItem('user')).toBeNull();
});

test('login normalizes legacy tiers and clears all data from the preceding account', async () => {
  storeAuthSession('first', 'basic', user);
  const client = mount();
  client.setQueryData(['inventory'], [{ restaurant_id: 1 }]);
  await act(async () => {
    await auth.login({
      token: 'second',
      tier: 'MASTER',
      user: { restaurant_id: 2, employee_id: 2 },
    });
  });
  expect(auth.tier).toBe('full');
  expect(screen.getByText('2:dark')).toBeInTheDocument();
  expect(client.getQueryData(['inventory'])).toBeUndefined();
});

test('logout immediately clears auth and cache while its request is pending', async () => {
  storeAuthSession('first', 'full', user);
  const client = mount();
  client.setQueryData(['inventory'], ['private']);
  let finish!: () => void;
  (logoutRequest as jest.Mock).mockImplementationOnce(
    () =>
      new Promise<void>(resolve => {
        finish = resolve;
      })
  );
  let pending!: Promise<void> | void;
  act(() => {
    pending = auth.logout();
  });
  expect(screen.getByText('signed out:dark')).toBeInTheDocument();
  expect(client.getQueryCache().getAll()).toHaveLength(0);
  await act(async () => {
    finish();
    await pending;
  });
  expect(logoutRequest).toHaveBeenCalledWith('first');
});

test('unknown tiers do not become full access', async () => {
  mount();
  await act(async () => {
    await expect(auth.login({ token: 'bad', tier: 'unknown', user })).rejects.toThrow(
      'Invalid login'
    );
  });
  expect(auth.user).toBeNull();
});

test('preference changes apply and persist the same resolved theme', () => {
  mount();
  act(() => auth.setPreferences({ theme: 'dark', auto_logout_minutes: 15 }));
  expect(screen.getByText('signed out:dark')).toBeInTheDocument();
  expect(document.documentElement).toHaveClass('dark');
  expect(JSON.parse(localStorage.getItem('preferences')!)).toEqual({
    theme: 'dark',
    auto_logout_minutes: 15,
  });
});

test('system theme follows device changes and removes its listener on unmount', () => {
  let listener!: () => void;
  const media = {
    matches: true,
    addEventListener: jest.fn((_: string, callback: () => void) => {
      listener = callback;
    }),
    removeEventListener: jest.fn(),
  };
  const matchMedia = window.matchMedia;
  window.matchMedia = jest.fn().mockReturnValue(media);
  const client = new QueryClient();
  const view = render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>
  );
  act(() => auth.setPreferences({ theme: 'system', auto_logout_minutes: 30 }));
  expect(auth.theme).toBe('dark');
  act(() => {
    media.matches = false;
    listener();
  });
  expect(auth.theme).toBe('light');
  view.unmount();
  expect(media.removeEventListener).toHaveBeenCalledWith('change', listener);
  window.matchMedia = matchMedia;
});

test('private local form state survives refresh but resets when the account changes', async () => {
  function Draft() {
    const { user } = useContext(AuthContext);
    const [value, setValue] = React.useState(String(user?.restaurant_id));
    return (
      <input
        aria-label="Private draft"
        value={value}
        onChange={event => setValue(event.target.value)}
      />
    );
  }
  storeAuthSession('first', 'full', user);
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Probe />
        <Draft />
      </AuthProvider>
    </QueryClientProvider>
  );
  fireEvent.change(screen.getByRole('textbox', { name: 'Private draft' }), {
    target: { value: 'First restaurant draft' },
  });
  act(() => {
    storeRefreshedToken('refreshed', getSessionVersion(), getSessionId());
  });
  expect(screen.getByRole('textbox')).toHaveValue('First restaurant draft');
  await act(async () => {
    await auth.login({ token: 'second', tier: 'full', user: { restaurant_id: 2, employee_id: 2 } });
  });
  expect(screen.getByRole('textbox')).toHaveValue('2');
});

// Existing choices take precedence over the new fallback.
test.each(['light', 'dark'] as const)(
  'stored explicit %s preference survives the redesign',
  mode => {
    localStorage.setItem('preferences', JSON.stringify({ theme: mode, auto_logout_minutes: 30 }));
    mount();
    expect(auth.theme).toBe(mode);
    expect(document.documentElement.dataset.theme).toBe(mode);
  }
);
