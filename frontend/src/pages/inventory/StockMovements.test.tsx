import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import userEvent from '@testing-library/user-event';
import StockMovements from './StockMovements';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({
  ...jest.requireActual('react-router-dom'),
  useNavigate: () => mockNavigate,
}));
jest.mock('./hooks/useStockMovements', () => ({
  useStockMovements: () => ({
    ingredientOptions: [{ ingredient_id: 101, ingredient_name: 'Tomatoes' }],
    movements: [],
    historyItems: [],
    loading: false,
    historyLoading: false,
    error: null,
    historyError: null,
    refreshData: jest.fn(),
  }),
}));

it('takes a selected ingredient to the canonical stock count instead of sending guessed stock identities', async () => {
  const user = userEvent.setup();
  render(<StockMovements />);
  fireEvent.click(screen.getByRole('button', { name: 'Adjust Inventory' }));
  const dialog = screen.getByRole('dialog');
  const select = within(dialog).getByRole('combobox');
  await user.click(select);
  await user.type(select, 'Tom');
  await user.click(await screen.findByRole('option', { name: 'Tomatoes' }));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Open Inventory Count' }));
  expect(mockNavigate).toHaveBeenCalledWith('/inventory/table', {
    state: { focusStock: { ingredientId: 101 } },
  });
});
