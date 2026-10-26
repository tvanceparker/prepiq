import type { ReactNode } from 'react';
import {
  act,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import dayjs from 'dayjs';
import * as api from '../../../api/inventory';
import type { PurchaseOrder, PurchaseOrderReceiptSummary } from '../../../interfaces/inventory';
import type { IngredientCartItem } from '../components/po-wizard';
import { usePurchaseOrders, type ReceiptDraft } from './usePurchaseOrders';
import PurchaseOrders from '../PurchaseOrders';

jest.mock('../../../api/inventory', () => ({
  getPurchaseOrders: jest.fn(),
  createPurchaseOrder: jest.fn(),
  addItemToPurchaseOrder: jest.fn(),
  updatePurchaseOrderItem: jest.fn(),
  removeItemFromPurchaseOrder: jest.fn(),
  deletePurchaseOrder: jest.fn(),
  updatePurchaseOrderStatus: jest.fn(),
  receivePurchaseOrder: jest.fn(),
  getIngredientNames: jest.fn(),
  generatePOSuggestions: jest.fn(),
  createPOsFromSuggestions: jest.fn(),
  getIngredientsStockLevels: jest.fn(),
  getIngredientSuppliers: jest.fn(),
  getLastEodDate: jest.fn(),
}));

const mocked = api as jest.Mocked<typeof api>;
const summary: PurchaseOrderReceiptSummary = {
  order_id: 5,
  status: 'delivered',
  actual_delivery_date: '2026-10-22',
  receipt_mode: 'received',
  requested_item_count: 1,
  newly_received_item_count: 1,
  already_received_item_count: 0,
  received_items: [],
};
const receipt: ReceiptDraft = {
  orderId: 5,
  deliveryDate: '2026-10-22',
  items: [
    {
      order_item_id: 9,
      ingredient_name: 'Tomato',
      quantity_ordered: 3,
      quantity_received: '2.5',
      unit: 'kg',
    },
  ],
};

function cartItem(supplierId = 301): IngredientCartItem {
  return {
    qtyPacks: 3,
    ingredient: { ingredient_id: 101, ingredient_name: 'Tomato' },
    supplier: {
      supplier_id: supplierId,
      ingredient_supplier_id: supplierId + 100,
      unit: 'g',
      pack_unit: 'g',
      pack_size: 4,
      quantity_per_pack_item: 250,
      unit_price: 0.02,
      lead_time_days: 2,
    },
  } as IngredientCartItem;
}

function mount(overrides: Partial<Parameters<typeof usePurchaseOrders>[0]> = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } },
  });
  const callbacks = {
    onOrderClosed: jest.fn(),
    onReceiptReceived: jest.fn(),
    onDraftsCreated: jest.fn(),
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return {
    ...renderHook(
      () =>
        usePurchaseOrders({
          status: 'cart',
          selectedOrderId: null,
          wizardOpen: false,
          wizardMode: null,
          horizonDays: 7,
          useCachedForecast: true,
          orderNotes: '',
          ...callbacks,
          ...overrides,
        }),
      { wrapper }
    ),
    client,
    callbacks,
  };
}

beforeEach(() => {
  jest.resetAllMocks();
  mocked.getPurchaseOrders.mockResolvedValue([]);
  mocked.getIngredientNames.mockResolvedValue([]);
  mocked.getIngredientsStockLevels.mockResolvedValue([]);
  mocked.getIngredientSuppliers.mockResolvedValue([]);
  mocked.getLastEodDate.mockResolvedValue({ last_eod_run_date: null });
});

test('receiving preserves physical quantities, exposes pending state, and refreshes affected stock views', async () => {
  let finish!: (value: PurchaseOrderReceiptSummary) => void;
  mocked.receivePurchaseOrder.mockReturnValue(
    new Promise(resolve => {
      finish = resolve;
    })
  );
  const { result, client, callbacks } = mount();
  const keys = [
    ['inventory', 'summary'],
    ['ingredients_stock_levels'],
    ['prep', 'recommendations'],
    ['alerts', 'feed'],
    ['activeAlertCount'],
  ];
  keys.forEach(key => client.setQueryData(key, { existing: true }));

  act(() => result.current.submitReceipt(receipt));
  await waitFor(() => expect(result.current.receiveOrderMut.isPending).toBe(true));
  expect(mocked.receivePurchaseOrder).toHaveBeenCalledWith(5, {
    actual_delivery_date: '2026-10-22',
    received_items: [{ order_item_id: 9, quantity_received: 2.5 }],
  });
  expect(callbacks.onReceiptReceived).not.toHaveBeenCalled();
  await act(async () => finish(summary));
  await waitFor(() => expect(result.current.receiveOrderMut.isSuccess).toBe(true));
  expect(callbacks.onReceiptReceived).toHaveBeenCalledTimes(1);
  keys.forEach(key => expect(client.getQueryState(key)?.isInvalidated).toBe(true));
});

test.each(['Infinity', 'NaN', '-1', '0', ''])(
  'invalid received quantity %s never reaches the backend',
  quantity => {
    const { result } = mount();
    act(() =>
      result.current.submitReceipt({
        ...receipt,
        items: [{ ...receipt.items[0], quantity_received: quantity }],
      })
    );
    expect(mocked.receivePurchaseOrder).not.toHaveBeenCalled();
    expect(result.current.snackbar.severity).toBe('warning');
  }
);

test('a failed receipt keeps the dialog workflow open and surfaces the server reason', async () => {
  mocked.receivePurchaseOrder.mockRejectedValue({
    response: { data: { detail: 'Receipt line belongs to another order.' } },
  });
  const { result, callbacks } = mount();
  act(() => result.current.submitReceipt(receipt));
  await waitFor(() => expect(result.current.receiveOrderMut.isError).toBe(true));
  expect(callbacks.onReceiptReceived).not.toHaveBeenCalled();
  expect(result.current.snackbar).toMatchObject({
    severity: 'error',
    message: 'Receipt line belongs to another order.',
  });
});

test('manual drafts multiply packs, items per pack and physical quantity exactly once', async () => {
  let finish!: (value: { order_id: number; total_order_price: number; status: 'cart' }) => void;
  mocked.createPurchaseOrder.mockReturnValue(
    new Promise(resolve => {
      finish = resolve;
    })
  );
  const { result, callbacks } = mount();
  act(() => result.current.setIngredientCart([cartItem()]));
  expect(result.current.ingredientCartTotals.total).toBe(60);
  expect(result.current.ingredientSidebarGroups[0].items[0]).toMatchObject({
    packSize: 1000,
    lineTotal: 60,
  });
  act(() => result.current.createIngredientOrdersMut.mutate());
  await waitFor(() => expect(result.current.createIngredientOrdersMut.isPending).toBe(true));
  expect(mocked.createPurchaseOrder).toHaveBeenCalledWith(
    expect.objectContaining({
      supplier_id: 301,
      items: [
        expect.objectContaining({
          quantity_ordered: 3000,
          pack_quantity: 1000,
          pack_count: 3,
          unit: 'g',
          unit_price: 0.02,
        }),
      ],
    })
  );
  expect(callbacks.onDraftsCreated).not.toHaveBeenCalled();
  await act(async () => finish({ order_id: 5, total_order_price: 60, status: 'cart' }));
  await waitFor(() => expect(result.current.createIngredientOrdersMut.isSuccess).toBe(true));
  expect(callbacks.onDraftsCreated).toHaveBeenCalledTimes(1);
  expect(result.current.ingredientCart).toEqual([]);
});

test('retry after a later supplier fails creates only the remaining supplier draft', async () => {
  mocked.createPurchaseOrder
    .mockResolvedValueOnce({ order_id: 5, total_order_price: 60, status: 'cart' })
    .mockRejectedValueOnce(new Error('Supplier unavailable'));
  const { result, callbacks } = mount();
  act(() => result.current.setIngredientCart([cartItem(301), cartItem(302)]));
  act(() => result.current.createIngredientOrdersMut.mutate());
  await waitFor(() => expect(result.current.createIngredientOrdersMut.isError).toBe(true));
  expect(result.current.ingredientCart.map(item => item.supplier.supplier_id)).toEqual([302]);
  expect(result.current.snackbar.message).toContain('1 supplier draft(s) were saved');
  expect(callbacks.onDraftsCreated).not.toHaveBeenCalled();
  mocked.createPurchaseOrder.mockResolvedValueOnce({
    order_id: 6,
    total_order_price: 60,
    status: 'cart',
  });
  act(() => result.current.createIngredientOrdersMut.mutate());
  await waitFor(() => expect(result.current.createIngredientOrdersMut.isSuccess).toBe(true));
  expect(mocked.createPurchaseOrder.mock.calls.map(([payload]) => payload.supplier_id)).toEqual([
    301, 302, 302,
  ]);
});

test('all cart quantities are validated before any supplier draft is saved', async () => {
  const { result } = mount();
  act(() => result.current.setIngredientCart([cartItem(301), { ...cartItem(302), qtyPacks: 1.5 }]));
  act(() => result.current.createIngredientOrdersMut.mutate());
  await waitFor(() => expect(result.current.createIngredientOrdersMut.isError).toBe(true));
  expect(mocked.createPurchaseOrder).not.toHaveBeenCalled();
  expect(result.current.ingredientCart).toHaveLength(2);
});

test('selected order data follows the canonical query cache after a line change', async () => {
  const order = {
    order_id: 5,
    status: 'cart',
    items: [{ order_item_id: 9, quantity_ordered: 1 }],
  } as PurchaseOrder;
  mocked.getPurchaseOrders.mockImplementation(async ({ status } = {}) =>
    status === 'cart' ? [order] : []
  );
  const { result } = mount({ selectedOrderId: 5 });
  await waitFor(() => expect(result.current.selectedOrder?.items[0].quantity_ordered).toBe(1));
  mocked.getPurchaseOrders.mockImplementation(async ({ status } = {}) =>
    status === 'cart' ? [{ ...order, items: [{ ...order.items[0], quantity_ordered: 2 }] }] : []
  );
  mocked.updatePurchaseOrderItem.mockResolvedValue({ order_id: 5, order_item_id: 9 } as never);
  act(() =>
    result.current.updateItemMut.mutate({
      order_id: 5,
      order_item_id: 9,
      updates: { quantity_ordered: 2 },
    })
  );
  await waitFor(() => expect(result.current.selectedOrder?.items[0].quantity_ordered).toBe(2));
});

test('the receipt dialog defaults to today and preserves entered quantities after a server failure', async () => {
  const order: PurchaseOrder = {
    order_id: 5,
    restaurant_id: 1,
    supplier_id: 301,
    supplier_name: 'Produce',
    order_date: '2026-10-20',
    expected_delivery_date: '2099-12-31',
    status: 'pending',
    total_order_price: 6,
    items: [
      {
        order_item_id: 9,
        order_id: 5,
        ingredient_id: 101,
        ingredient_name: 'Tomato',
        quantity_ordered: 3,
        unit: 'kg',
        unit_price: 2,
        total_item_price: 6,
      },
    ],
  };
  mocked.getPurchaseOrders.mockImplementation(async ({ status } = {}) =>
    status === 'pending' ? [order] : []
  );
  mocked.receivePurchaseOrder.mockRejectedValueOnce(new Error('Receipt could not be saved.'));
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  render(
    <QueryClientProvider client={client}>
      <PurchaseOrders />
    </QueryClientProvider>
  );
  fireEvent.click(await screen.findByRole('button', { name: /^Pending/ }));
  fireEvent.click(await screen.findByRole('button', { name: /PO #5/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Receive order' }));
  const dialog = screen.getByRole('dialog', { name: 'Receive PO #5' });
  expect(within(dialog).getByLabelText('Actual delivery date')).toHaveValue(
    dayjs().format('YYYY-MM-DD')
  );
  fireEvent.change(within(dialog).getByRole('spinbutton', { name: 'Received Tomato (kg)' }), {
    target: { value: '2.5' },
  });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm receipt' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Receipt could not be saved.');
  expect(within(dialog).getByRole('spinbutton', { name: 'Received Tomato (kg)' })).toHaveValue(2.5);
  mocked.receivePurchaseOrder.mockResolvedValueOnce(summary);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm receipt' }));
  await waitFor(() =>
    expect(screen.queryByRole('dialog', { name: 'Receive PO #5' })).not.toBeInTheDocument()
  );
  expect(
    mocked.receivePurchaseOrder.mock.calls.map(([, payload]) => payload?.received_items)
  ).toEqual([
    [{ order_item_id: 9, quantity_received: 2.5 }],
    [{ order_item_id: 9, quantity_received: 2.5 }],
  ]);
});

test('a failed order query displays a retryable error rather than an empty queue', async () => {
  mocked.getPurchaseOrders.mockRejectedValue(new Error('Network unavailable'));
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  render(
    <QueryClientProvider client={client}>
      <PurchaseOrders />
    </QueryClientProvider>
  );
  expect(await screen.findByText(/Orders could not be loaded/)).toBeInTheDocument();
  expect(screen.queryByText('No draft orders')).not.toBeInTheDocument();
  mocked.getPurchaseOrders.mockResolvedValue([]);
  fireEvent.click(screen.getByRole('button', { name: 'Retry orders' }));
  expect(await screen.findByText('No draft orders')).toBeInTheDocument();
});
