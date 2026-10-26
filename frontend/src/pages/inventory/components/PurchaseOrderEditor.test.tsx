import type { ComponentProps } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { PurchaseOrder } from '../../../interfaces/inventory';
import PurchaseOrderEditor from './PurchaseOrderEditor';

const order: PurchaseOrder = {
  order_id: 5,
  restaurant_id: 1,
  supplier_id: 301,
  supplier_name: 'Produce',
  order_date: '2026-10-22',
  status: 'cart',
  total_order_price: 0,
  items: [],
};

function props() {
  const mutation = () => ({ mutate: jest.fn(), isPending: false });
  return {
    order,
    ingredientNames: [{ ingredient_id: 101, ingredient_name: 'Tomato' }],
    actions: {
      addItemMut: mutation(),
      updateItemMut: mutation(),
      removeItemMut: mutation(),
      deleteOrderMut: mutation(),
      updateStatusMut: mutation(),
      showToast: jest.fn(),
    },
    onClose: jest.fn(),
    onReceive: jest.fn(),
  };
}

test('query and notification rerenders preserve an in-progress line form', () => {
  const initial = props();
  const { rerender } = render(
    <PurchaseOrderEditor {...(initial as unknown as ComponentProps<typeof PurchaseOrderEditor>)} />
  );
  fireEvent.change(screen.getByRole('textbox', { name: 'Qty' }), { target: { value: '7.5' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Unit Price' }), {
    target: { value: '2.50' },
  });
  rerender(
    <PurchaseOrderEditor
      {...({
        ...initial,
        order: { ...order, notes: 'Refreshed from server' },
      } as unknown as ComponentProps<typeof PurchaseOrderEditor>)}
    />
  );
  expect(screen.getByRole('textbox', { name: 'Qty' })).toHaveValue('7.5');
  expect(screen.getByRole('textbox', { name: 'Unit Price' })).toHaveValue('2.50');
});

test('line input clears after a successful save and remains available during a failure', async () => {
  const user = userEvent.setup();
  const initial = props();
  render(
    <PurchaseOrderEditor {...(initial as unknown as ComponentProps<typeof PurchaseOrderEditor>)} />
  );
  await user.type(screen.getByRole('combobox', { name: 'Ingredient' }), 'Tom');
  await user.click(await screen.findByRole('option', { name: 'Tomato' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Qty' }), { target: { value: '3' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Unit Price' }), {
    target: { value: '2.50' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Add Item' }));
  expect(initial.actions.addItemMut.mutate).toHaveBeenCalledWith(
    expect.objectContaining({
      order_id: 5,
      item: expect.objectContaining({ ingredient_id: 101, quantity_ordered: 3, unit_price: 2.5 }),
    }),
    expect.any(Object)
  );
  expect(screen.getByRole('textbox', { name: 'Qty' })).toHaveValue('3');
  const callbacks = initial.actions.addItemMut.mutate.mock.calls[0][1];
  act(() => callbacks.onSuccess());
  expect(screen.getByRole('textbox', { name: 'Qty' })).toHaveValue('');
});

test('submitting a draft disables the action while the request is pending', () => {
  const initial = props();
  const { rerender } = render(
    <PurchaseOrderEditor {...(initial as unknown as ComponentProps<typeof PurchaseOrderEditor>)} />
  );
  fireEvent.click(screen.getByRole('button', { name: 'Submit Draft' }));
  expect(initial.actions.updateStatusMut.mutate).toHaveBeenCalledWith({
    order_id: 5,
    status: 'pending',
  });
  rerender(
    <PurchaseOrderEditor
      {...({
        ...initial,
        actions: {
          ...initial.actions,
          updateStatusMut: { ...initial.actions.updateStatusMut, isPending: true },
        },
      } as unknown as ComponentProps<typeof PurchaseOrderEditor>)}
    />
  );
  expect(screen.getByRole('button', { name: 'Submitting...' })).toBeDisabled();
});
