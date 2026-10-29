import React from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMenuItem, getMenuItems, updateMenuItem } from '../../../api/dashboard';
import { useDashboardForm } from './useDashboardForm';

jest.mock('../../../api/dashboard', () => ({
  createMenuItem: jest.fn(),
  getMenuItems: jest.fn(),
  updateMenuItem: jest.fn(),
}));
const item = { menu_item_id: 7, name: 'Soup', category: 'Lunch', price: 5, is_active: true };
function setup() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return renderHook(useDashboardForm, { wrapper });
}
beforeEach(() => {
  jest.resetAllMocks();
});

it('keeps loaded items after a failed edit and clears the error when the same edit succeeds', async () => {
  (getMenuItems as jest.Mock).mockResolvedValue([item]);
  (updateMenuItem as jest.Mock)
    .mockRejectedValueOnce(new Error('Price change rejected'))
    .mockResolvedValueOnce({ ...item, price: 6 });
  const { result } = setup();
  await waitFor(() => expect(result.current.menuItems).toEqual([item]));
  await act(async () => {
    await expect(result.current.editItem(7, { price: 6 })).rejects.toThrow('Price change rejected');
  });
  await waitFor(() => expect(result.current.error?.message).toBe('Price change rejected'));
  expect(result.current.menuItems).toEqual([item]);
  await act(async () => {
    await result.current.editItem(7, { price: 6 });
  });
  await waitFor(() => expect(result.current.error).toBeNull());
  expect(result.current.menuItems).toEqual([{ ...item, price: 6 }]);
  expect(updateMenuItem).toHaveBeenLastCalledWith(7, { price: 6 });
  expect(createMenuItem).not.toHaveBeenCalled();
});

it('retries a failed initial load through the same query', async () => {
  (getMenuItems as jest.Mock)
    .mockRejectedValueOnce(new Error('Menu unavailable'))
    .mockResolvedValueOnce([item]);
  const { result } = setup();
  await waitFor(() => expect(result.current.error?.message).toBe('Menu unavailable'));
  await act(async () => {
    await result.current.retry();
  });
  await waitFor(() => expect(result.current.menuItems).toEqual([item]));
  expect(result.current.error).toBeNull();
});
