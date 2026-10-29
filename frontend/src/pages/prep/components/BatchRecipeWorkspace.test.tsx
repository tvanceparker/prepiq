import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import BatchRecipeWorkspace from './BatchRecipeWorkspace';
import { MemoryRouter } from 'react-router-dom';
import * as api from '../../../api/prep';
jest.mock('../../../api/prep', () => ({
  getBatchRecipes: jest.fn(),
  getIngredients: jest.fn(),
  getBatchRecipeUsage: jest.fn(),
  createBatchRecipe: jest.fn(),
  updateBatchRecipe: jest.fn(),
  deleteBatchRecipe: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.getBatchRecipes.mockResolvedValue([
    {
      batch_recipe_id: 20,
      name: 'Soup',
      yield_quantity: 4,
      yield_unit: 'l',
      ingredients: [
        {
          ingredient_type: 'batch',
          reference_id: 7,
          ingredient_name: 'Prepared stock',
          ingredient_id: null,
          quantity_used: 2,
          unit: 'l',
        },
      ],
    },
    {
      batch_recipe_id: 7,
      name: 'Prepared stock',
      yield_quantity: 10,
      yield_unit: 'l',
      ingredients: [],
    },
  ]);
  mocked.getIngredients.mockResolvedValue([
    { ingredient_id: 7, name: 'Raw stock powder', unit: 'kg' },
  ]);
  mocked.getBatchRecipeUsage.mockResolvedValue({
    batch_recipe_id: 20,
    batch_recipe_name: 'Soup',
    is_active: true,
    usage: {
      recipes: [],
      batches: [],
      recipe_count: 0,
      batch_count: 0,
      prep_schedule_count: 0,
      inventory_lot_count: 0,
    },
  });
});
afterEach(() => client.clear());
it('preserves a nested batch component and the in-progress draft when save or a background query refresh fails', async () => {
  mocked.updateBatchRecipe
    .mockRejectedValueOnce(new Error('Recipe is locked. Retry.'))
    .mockResolvedValueOnce({ success: true });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <BatchRecipeWorkspace title="Batch Recipes" description="Test production catalog" />
      </MemoryRouter>
    </QueryClientProvider>
  );
  fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Name' }), {
    target: { value: 'Soup for service' },
  });
  await client.invalidateQueries({ queryKey: ['catalog', 'batchRecipes'] });
  expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('Soup for service');
  fireEvent.click(screen.getByRole('button', { name: 'Save Batch Recipe' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Recipe is locked');
  expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('Soup for service');
  expect(mocked.updateBatchRecipe).toHaveBeenCalledWith(
    20,
    expect.objectContaining({
      name: 'Soup for service',
      yield_quantity: 4,
      ingredients: [
        expect.objectContaining({
          ingredient_type: 'batch',
          reference_id: 7,
          quantity_used: 2,
          unit: 'l',
          ingredient_id: undefined,
        }),
      ],
    })
  );
  fireEvent.click(screen.getByRole('button', { name: 'Save Batch Recipe' }));
  await waitFor(() =>
    expect(screen.queryByRole('button', { name: 'Save Batch Recipe' })).not.toBeInTheDocument()
  );
});
