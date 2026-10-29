import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useWasteDashboard } from './useWasteDashboard';
import { getWasteAnalytics } from '../../../api/wasteAnalytics';
jest.mock('../../../api/wasteAnalytics', () => ({ getWasteAnalytics: jest.fn() }));
it('keeps recorded daily totals intact when selecting a type whose daily breakdown is unavailable', async () => {
  const trend = [
    { bucket_start: '2026-10-20', total_quantity: 2, total_cost: 10 },
    { bucket_start: '2026-10-21', total_quantity: 1, total_cost: 30 },
  ];
  (getWasteAnalytics as jest.Mock).mockResolvedValue({
    total_waste_cost: 40,
    trend,
    by_type: [{ usage_type: 'spoilage', total_cost: 10 }],
    insights: [],
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  const Wrapper = ({ children }: PropsWithChildren) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result, unmount } = renderHook(() => useWasteDashboard(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.filteredTrend).toEqual(trend));
  act(() => result.current.setTypeFilter('spoilage'));
  expect(result.current.filteredTrend).toEqual(trend);
  unmount();
  client.clear();
});
