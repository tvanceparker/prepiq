import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthContext } from '../../../contexts/AuthContext';
import { useAccountSettings } from './useAccountSettings';
import { useRestaurantSettings } from './useRestaurantSettings';
import * as api from '../../../api/settings';
import type { Preferences } from '../../../interfaces/auth';

jest.mock('../../../api/settings', () => ({
  getAccountInfo: jest.fn(), getRestaurantSettings: jest.fn(), updateRestaurantSettings: jest.fn(),
  updateUserPreferences: jest.fn(), updateEmail: jest.fn(), updatePhone: jest.fn(), changePassword: jest.fn(),
}));
jest.mock('../../../contexts/AuthContext', () => ({
  AuthContext: require('react').createContext({
    preferences: { theme: 'light', auto_logout_minutes: 30 }, setPreferences: jest.fn(),
  }),
}));
const mocked = api as jest.Mocked<typeof api>;
const setPreferences = jest.fn();
let client: QueryClient;
function Wrapper({ children }: PropsWithChildren) {
  const defaults = React.useContext(AuthContext);
  return (
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={{ ...defaults, setPreferences }}>{children}</AuthContext.Provider>
    </QueryClientProvider>
  );
}
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.getAccountInfo.mockResolvedValue({ name: 'Owner', email: 'owner@example.com', preferences: { theme: 'light', auto_logout_minutes: 30 } });
  mocked.getRestaurantSettings.mockResolvedValue({ forecast_length: 7, eod_run_when_closed: false, eod_run_after_close_mins: 30, inventory_deduction_mode: 'eod' });
});
afterEach(() => client.clear());

it('tracks account mutation pending state and applies successful preferences to the auth context', async () => {
  let complete!: (preferences: Preferences) => void;
  mocked.updateUserPreferences.mockReturnValue(new Promise(resolve => { complete = resolve; }));
  const { result } = renderHook(() => useAccountSettings(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.accountInfo?.name).toBe('Owner'));
  const preferences: Preferences = { theme: 'system', auto_logout_minutes: 45 };
  let request!: Promise<Preferences>;
  act(() => { request = result.current.savePreferences(preferences); });
  await waitFor(() => expect(result.current.updateLoading).toBe(true));
  expect(setPreferences).not.toHaveBeenCalled();
  await act(async () => { complete(preferences); await request; });
  await waitFor(() => expect(result.current.updateLoading).toBe(false));
  expect(setPreferences).toHaveBeenCalledWith(preferences);
  expect(result.current.accountInfo?.preferences).toEqual(preferences);
});

it('rejects failed preference saves without applying them to auth state', async () => {
  mocked.updateUserPreferences.mockRejectedValue(new Error('Save failed'));
  const { result } = renderHook(() => useAccountSettings(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.accountInfo?.name).toBe('Owner'));
  await act(async () => {
    await expect(result.current.savePreferences({ theme: 'dark', auto_logout_minutes: 45 })).rejects.toThrow('Save failed');
  });
  expect(setPreferences).not.toHaveBeenCalled();
  expect(result.current.accountInfo?.preferences.theme).toBe('light');
});

it('keeps the restaurant save pending flag active until the server finishes', async () => {
  let complete!: (settings: Awaited<ReturnType<typeof api.getRestaurantSettings>>) => void;
  mocked.updateRestaurantSettings.mockReturnValue(new Promise(resolve => { complete = resolve; }));
  const { result } = renderHook(() => useRestaurantSettings(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.settings?.forecast_length).toBe(7));
  let request!: ReturnType<typeof result.current.saveSettings>;
  act(() => { request = result.current.saveSettings({ forecast_length: 14 }); });
  await waitFor(() => expect(result.current.saving).toBe(true));
  await act(async () => { complete({ ...result.current.settings!, forecast_length: 14 }); await request; });
  await waitFor(() => expect(result.current.saving).toBe(false));
  expect(result.current.settings?.forecast_length).toBe(14);
});
