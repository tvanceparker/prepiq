import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import SalesExplorerTable from './SalesExplorerTable';

it('retains correction values and failure feedback in its modal, then retries the actual sale identity', async () => {
  const update = jest
    .fn()
    .mockRejectedValueOnce(new Error('Sale update rejected'))
    .mockResolvedValueOnce({ success: true });
  const record = {
    sale_id: 42,
    menu_item_id: 11,
    sale_timestamp: '2026-10-20T02:00:00',
    menu_item_name: 'House burger',
    quantity_sold: 3,
    sales_channel: 'Dine-in',
    revenue: 45,
  };
  render(
    <SalesExplorerTable
      data={[record]}
      loading={false}
      updateSaleRecord={update}
      salesChannels={['Dine-in', 'Delivery']}
    />
  );
  fireEvent.click(screen.getByRole('button', { name: 'Edit sale 42' }));
  const modal = screen.getByRole('dialog', { name: 'Edit Sale' });
  fireEvent.change(within(modal).getByLabelText('Quantity'), { target: { value: '5' } });
  fireEvent.click(within(modal).getByRole('button', { name: 'Save' }));
  expect(await within(modal).findByRole('alert')).toHaveTextContent('Sale update rejected');
  expect(within(modal).getByLabelText('Quantity')).toHaveValue(5);
  fireEvent.click(within(modal).getByRole('button', { name: 'Save' }));
  expect(await screen.findByText('Sale updated successfully!')).toBeInTheDocument();
  expect(update.mock.calls).toEqual([
    [
      42,
      {
        sale_timestamp: record.sale_timestamp,
        menu_item_id: 11,
        quantity_sold: 5,
        sales_channel: 'Dine-in',
      },
    ],
    [
      42,
      {
        sale_timestamp: record.sale_timestamp,
        menu_item_id: 11,
        quantity_sold: 5,
        sales_channel: 'Dine-in',
      },
    ],
  ]);
});
