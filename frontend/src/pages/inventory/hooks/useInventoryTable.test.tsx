import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useInventoryTable, useLotInfo } from './useInventoryTable';
import * as api from '../../../api/inventory';
import type { LotInfo } from '../../../interfaces/inventory';

jest.mock('../../../api/inventory', () => ({
  fetchLotInfo: jest.fn(), fetchAllInventory: jest.fn(), getIngredientsStockLevels: jest.fn(),
  getInventoryDeductionDiscrepancies: jest.fn(), adjustInventory: jest.fn(), setInventoryCurrentStock: jest.fn(),
  fetchUsedUsageLogs: jest.fn(), fetchWastedUsageLogs: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
const Wrapper = ({ children }: PropsWithChildren) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.fetchAllInventory.mockResolvedValue([]);
  mocked.getIngredientsStockLevels.mockResolvedValue([]);
  mocked.getInventoryDeductionDiscrepancies.mockResolvedValue([]);
});
afterEach(() => client.clear());

it('does not replace the selected lot with an older delayed response', async () => {
  let completeFirst!: (lot: LotInfo) => void;
  mocked.fetchLotInfo.mockReturnValueOnce(new Promise(resolve => { completeFirst = resolve; }));
  mocked.fetchLotInfo.mockResolvedValue({ lot_id: 20, delivery_date: '2026-10-22', received_quantity: 5, status: 'available' });
  const { result, rerender } = renderHook(({ lotId }) => useLotInfo(lotId), { initialProps: { lotId: 10 }, wrapper: Wrapper });
  await waitFor(() => expect(mocked.fetchLotInfo).toHaveBeenCalledWith(10));
  rerender({ lotId: 20 });
  await waitFor(() => expect(result.current.lotInfo?.lot_id).toBe(20));
  await act(async () => { completeFirst({ lot_id: 10, delivery_date: '2026-10-20', received_quantity: 3, status: 'available' }); });
  expect(result.current.lotInfo?.lot_id).toBe(20);
});

it('keeps count failures visible and refreshes stock/review queries after success', async () => {
  const { result } = renderHook(() => useInventoryTable(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.loading).toBe(false));
  mocked.setInventoryCurrentStock.mockRejectedValueOnce(new Error('Count rejected'));
  await act(async () => {
    await expect(result.current.setCurrentStock({ inventory_id: 5, counted_quantity: 9 })).rejects.toThrow('Count rejected');
  });
  expect(mocked.fetchAllInventory).toHaveBeenCalledTimes(1);
  mocked.setInventoryCurrentStock.mockResolvedValue({ success: true, message: 'Count saved', adjusted_quantity: 2, previous_quantity_on_hand: 7, current_quantity_on_hand: 9, resolved_deduction_alerts: 1 });
  await act(async () => { await result.current.setCurrentStock({ inventory_id: 5, counted_quantity: 9 }); });
  expect(mocked.fetchAllInventory).toHaveBeenCalledTimes(2);
  expect(mocked.getIngredientsStockLevels).toHaveBeenCalledTimes(2);
  expect(mocked.getInventoryDeductionDiscrepancies).toHaveBeenCalledTimes(2);
});
