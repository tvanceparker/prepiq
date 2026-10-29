import { PropsWithChildren } from 'react';
import { act, renderHook } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useWasteLogs } from './useWasteLogs';
import * as api from '../../../api/prep';
jest.mock('../../../api/prep', () => ({
  createWasteLog: jest.fn(),
  getWasteLogs: jest.fn(),
  getIngredients: jest.fn(),
  getBatchRecipes: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
const Wrapper = ({ children }: PropsWithChildren) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
);
const draft = {
  item: 'batch:7',
  quantity: '0.5',
  unit: 'kg',
  wasteType: 'spoilage',
  reason: 'expired',
  notes: '',
};
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.getWasteLogs.mockResolvedValue([]);
  mocked.getIngredients.mockResolvedValue([]);
  mocked.getBatchRecipes.mockResolvedValue([]);
  Object.defineProperty(global, 'crypto', {
    configurable: true,
    value: { randomUUID: jest.fn().mockReturnValue('12345678-1234-1234-1234-123456789012') },
  });
});
afterEach(() => client.clear());
it('retries an uncertain write with the same request body and invalidates inventory and alert projections', async () => {
  const invalidate = jest.spyOn(client, 'invalidateQueries');
  const { result } = renderHook(() => useWasteLogs({ waste_type: 'spoilage' }), {
    wrapper: Wrapper,
  });
  mocked.createWasteLog
    .mockRejectedValueOnce(new Error('Network error'))
    .mockResolvedValueOnce({ success: true });
  await act(async () => {
    await expect(result.current.submit(draft)).rejects.toThrow('Network error');
  });
  expect(result.current.locked).toBe(true);
  await act(async () => {
    await result.current.submit({ ...draft, quantity: '100' });
  });
  expect(mocked.createWasteLog.mock.calls[0][0]).toEqual(mocked.createWasteLog.mock.calls[1][0]);
  expect(mocked.createWasteLog.mock.calls[1][0]).toMatchObject({
    batch_recipe_id: 7,
    quantity_wasted: 0.5,
    request_key: expect.any(String),
  });
  expect(result.current.locked).toBe(false);
  for (const key of ['prep', 'inventory', 'ingredients_stock_levels', 'alerts', 'activeAlertCount'])
    expect(invalidate).toHaveBeenCalledWith({ queryKey: [key] });
  expect(mocked.getWasteLogs).toHaveBeenCalledWith({ waste_type: 'spoilage' });
});
it('allows correction after a confirmed validation rejection and never writes an invalid quantity', async () => {
  const { result } = renderHook(() => useWasteLogs({}), { wrapper: Wrapper });
  await act(async () => {
    await expect(result.current.submit({ ...draft, quantity: 'Infinity' })).rejects.toThrow();
  });
  expect(mocked.createWasteLog).not.toHaveBeenCalled();
  mocked.createWasteLog.mockRejectedValueOnce({ response: { status: 400 } });
  await act(async () => {
    await expect(result.current.submit(draft)).rejects.toMatchObject({ response: { status: 400 } });
  });
  expect(result.current.locked).toBe(false);
  mocked.createWasteLog.mockResolvedValue({ success: true });
  await act(async () => {
    await result.current.submit({ ...draft, quantity: '0.25' });
  });
  expect(mocked.createWasteLog.mock.calls[1][0].quantity_wasted).toBe(0.25);
});
