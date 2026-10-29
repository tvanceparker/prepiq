import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Suppliers from './Suppliers';
import * as api from '../../api/inventory';
jest.mock('../../api/inventory', () => ({
  fetchAllSuppliers: jest.fn(),
  getIngredientNames: jest.fn(),
  createSupplier: jest.fn(),
  updateSupplier: jest.fn(),
  createIngredientSupplier: jest.fn(),
  updateIngredientSupplier: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.fetchAllSuppliers.mockResolvedValue({ success: true, data: [], message: '' });
  mocked.getIngredientNames.mockResolvedValue([]);
});
afterEach(() => client.clear());
it('keeps a rejected supplier draft and server error in its dialog, then closes only after a successful retry', async () => {
  mocked.createSupplier
    .mockRejectedValueOnce(new Error('Supplier name is already in use.'))
    .mockResolvedValueOnce({ success: true });
  render(
    <QueryClientProvider client={client}>
      <Suppliers />
    </QueryClientProvider>
  );
  fireEvent.click(screen.getByRole('button', { name: 'Add Supplier' }));
  const dialog = await screen.findByRole('dialog');
  fireEvent.change(within(dialog).getByRole('textbox', { name: 'Name' }), {
    target: { value: 'Produce Cooperative' },
  });
  fireEvent.change(within(dialog).getByRole('textbox', { name: 'Contact info' }), {
    target: { value: 'Orders desk' },
  });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Save Supplier' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('already in use');
  expect(within(dialog).getByRole('textbox', { name: 'Name' })).toHaveValue('Produce Cooperative');
  expect(within(dialog).getByRole('textbox', { name: 'Contact info' })).toHaveValue('Orders desk');
  expect(mocked.createSupplier).toHaveBeenCalledWith(
    expect.objectContaining({
      name: 'Produce Cooperative',
      contact_info: 'Orders desk',
      rating: 5,
      is_active: true,
    })
  );
  fireEvent.click(within(dialog).getByRole('button', { name: 'Save Supplier' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(mocked.createSupplier).toHaveBeenCalledTimes(2);
});
