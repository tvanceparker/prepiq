import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import LotAdjustDialog from './LotAdjustDialog';

const props = {
  open: true,
  onClose: jest.fn(),
  mode: 'review' as const,
  inventoryId: 7,
  inventoryName: 'Tomato',
  unit: 'kg',
  inventoryQuantity: 12,
  lots: [],
  defaultLotId: null,
  onSubmitAdjustment: jest.fn(),
  onSubmitCount: jest.fn(),
};
beforeEach(() => jest.clearAllMocks());

test('a blank physical count never becomes an accidental zero; an explicit zero is valid', async () => {
  render(<LotAdjustDialog {...props} />);
  fireEvent.click(screen.getByRole('button', { name: 'Set current stock' }));
  expect(props.onSubmitCount).not.toHaveBeenCalled();
  expect(screen.getByRole('alert')).toHaveTextContent('zero or greater');
  fireEvent.change(screen.getByRole('spinbutton', { name: 'Current counted stock (kg)' }), {
    target: { value: '0' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Set current stock' }));
  await waitFor(() =>
    expect(props.onSubmitCount).toHaveBeenCalledWith(
      expect.objectContaining({ inventory_id: 7, counted_quantity: 0 })
    )
  );
});

test('query refreshes and rejected saves keep the operator’s entered count', async () => {
  props.onSubmitCount.mockRejectedValueOnce(new Error('Stock is locked. Retry the count.'));
  const view = render(<LotAdjustDialog {...props} />);
  fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '8.5' } });
  view.rerender(<LotAdjustDialog {...props} lots={[]} inventoryQuantity={11} />);
  expect(screen.getByRole('spinbutton')).toHaveValue(8.5);
  fireEvent.click(screen.getByRole('button', { name: 'Set current stock' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Stock is locked');
  expect(screen.getByRole('spinbutton')).toHaveValue(8.5);
  expect(props.onClose).not.toHaveBeenCalled();
});
