import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import StockMovements from './StockMovements';

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => ({ ...jest.requireActual('react-router-dom'), useNavigate: () => mockNavigate }));
jest.mock('./hooks/useStockMovements', () => ({
  useStockMovements: () => ({
    ingredientOptions: [{ ingredient_id: 101, ingredient_name: 'Tomatoes' }], movements: [], historyItems: [],
    loading: false, historyLoading: false, error: null, historyError: null, refreshData: jest.fn(),
  }),
}));
jest.mock('material-react-table', () => ({ MaterialReactTable: () => <div>Ledger</div> }));

it('takes a selected ingredient to the canonical stock count instead of sending guessed stock identities', async () => {
  render(<StockMovements />);
  fireEvent.click(screen.getByRole('button', { name: 'Adjust Inventory' }));
  const dialog = screen.getByRole('dialog');
  const select = within(dialog).getByRole('combobox');
  fireEvent.change(select, { target: { value: 'Tom' } });
  fireEvent.click(await screen.findByRole('option', { name: 'Tomatoes' }));
  fireEvent.click(within(dialog).getByRole('button', { name: 'Open Inventory Count' }));
  expect(mockNavigate).toHaveBeenCalledWith('/inventory/table', { state: { focusStock: { ingredientId: 101 } } });
});
