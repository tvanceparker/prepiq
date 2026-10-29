import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import useAlertsFeed from './useAlertsFeed';
import useAlertCount from '../../../hooks/useAlertCount';
import * as api from '../../../api/alerts';

jest.mock('../../../api/alerts', () => ({
  fetchActiveAlerts: jest.fn(),
  fetchAllAlerts: jest.fn(),
  fetchActiveAlertCount: jest.fn(),
  acknowledgeAlert: jest.fn(),
  resolveAlert: jest.fn(),
  fixAlert: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
const clients: QueryClient[] = [];
const notification = (id = 1) => ({
  alert_id: id,
  alert_type: 'Inventory:DeductionFailed',
  status: 'Active',
  severity: 'Urgent',
});
const deferred = <T,>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(complete => {
    resolve = complete;
  });
  return { promise, resolve };
};
function wrapper() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  clients.push(client);
  return ({ children }: PropsWithChildren) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
}
beforeEach(() => {
  jest.resetAllMocks();
  mocked.fetchActiveAlerts.mockResolvedValue([]);
  mocked.fetchAllAlerts.mockResolvedValue([]);
  mocked.fetchActiveAlertCount.mockResolvedValue({ count: 1 });
});
afterEach(() => clients.splice(0).forEach(client => client.clear()));

it('keeps a delayed active page out of the all-alert feed after changing mode', async () => {
  const nextPage = deferred<apiReturn[]>();
  mocked.fetchActiveAlerts
    .mockResolvedValueOnce([notification(1), notification(2)])
    .mockReturnValueOnce(nextPage.promise);
  mocked.fetchAllAlerts.mockResolvedValue([notification(9)]);
  const { result } = renderHook(() => useAlertsFeed({ pageSize: 2 }), { wrapper: wrapper() });
  await waitFor(() => expect(result.current.alerts).toHaveLength(2));
  act(() => result.current.loadMore());
  await waitFor(() => expect(mocked.fetchActiveAlerts).toHaveBeenLastCalledWith(2, 2));
  act(() => result.current.setFeedMode('all'));
  await waitFor(() => expect(result.current.alerts.map(alert => alert.alert_id)).toEqual([9]));
  await act(async () => nextPage.resolve([notification(3)]));
  expect(result.current.alerts.map(alert => alert.alert_id)).toEqual([9]);
  expect(mocked.fetchAllAlerts).toHaveBeenCalledWith(0, 2);
});
type apiReturn = ReturnType<typeof notification>;

it.each(['acknowledge', 'resolve', 'fix'] as const)(
  'rejects a failed %s without removing the alert',
  async operation => {
    mocked.fetchActiveAlerts.mockResolvedValue([notification()]);
    const requestError = new Error('Server rejected the change');
    mocked.acknowledgeAlert.mockRejectedValue(requestError);
    mocked.resolveAlert.mockRejectedValue(requestError);
    mocked.fixAlert.mockRejectedValue(requestError);
    const { result } = renderHook(() => useAlertsFeed(), { wrapper: wrapper() });
    await waitFor(() => expect(result.current.alerts).toHaveLength(1));
    await act(async () => {
      const request =
        operation === 'fix'
          ? result.current.fix(1, { target_quantity_on_hand: 2 })
          : result.current[operation](1);
      await expect(request).rejects.toThrow('Server rejected the change');
    });
    expect(result.current.alerts[0].status).toBe('active');
    expect(result.current.error).toBe('Server rejected the change');
  }
);

it('refreshes the feed and shared badge only after a successful resolution', async () => {
  const resolution = deferred<apiReturn>();
  mocked.fetchActiveAlerts.mockResolvedValueOnce([notification()]);
  mocked.fetchActiveAlertCount.mockResolvedValueOnce({ count: 1 }).mockResolvedValue({ count: 0 });
  mocked.resolveAlert.mockReturnValue(resolution.promise);
  const { result } = renderHook(() => ({ feed: useAlertsFeed(), badge: useAlertCount(0) }), {
    wrapper: wrapper(),
  });
  await waitFor(() => expect(result.current.feed.alerts).toHaveLength(1));
  await waitFor(() => expect(result.current.badge.count).toBe(1));
  let request!: Promise<void>;
  act(() => {
    request = result.current.feed.resolve(1);
  });
  expect(result.current.feed.alerts).toHaveLength(1);
  await act(async () => {
    resolution.resolve({ ...notification(), status: 'Resolved' });
    await request;
  });
  await waitFor(() => expect(result.current.feed.alerts).toEqual([]));
  expect(result.current.badge.count).toBe(0);
});
