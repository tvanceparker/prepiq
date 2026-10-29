import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import PrepBatches from '../../menu/PrepBatches';
import BatchRecipes from '../BatchRecipes';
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

function renderPage(page: JSX.Element) {
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        {page}
      </MemoryRouter>
    </QueryClientProvider>
  );
}

it.each([
  ['Prep Batches', PrepBatches],
  ['Batch Recipes', BatchRecipes],
] as const)(
  'creates %s in the page beside its library, with keyboard focus and cancel behavior',
  async (title, Page) => {
    const user = userEvent.setup();
    renderPage(<Page />);
    await screen.findByRole('button', { name: 'Edit' });
    expect(screen.getByRole('heading', { name: title, level: 1 })).toBeInTheDocument();
    const start = screen.getByRole('button', { name: 'New Batch Recipe' });
    await user.click(start);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Batch library' })).toBeVisible();
    const form = screen.getByRole('form', { name: 'New batch recipe' });
    expect(within(form).getByRole('textbox', { name: 'Name' })).toHaveFocus();
    await user.type(within(form).getByRole('textbox', { name: 'Name' }), 'Draft batch');
    await user.click(within(form).getByRole('button', { name: 'Cancel' }));
    expect(start).toHaveFocus();
    expect(mocked.createBatchRecipe).not.toHaveBeenCalled();
    await user.click(start);
    expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('');
  }
);

it('retains a new batch through failed save/refetch, preserves a nested component ID and selects the created batch on retry', async () => {
  const user = userEvent.setup();
  mocked.createBatchRecipe
    .mockRejectedValueOnce(new Error('Catalog busy. Try again.'))
    .mockImplementationOnce(async payload => {
      mocked.getBatchRecipes.mockResolvedValue([
        { batch_recipe_id: 42, ...payload, ingredients: [] },
      ]);
      return { batch_recipe_id: 42 };
    });
  renderPage(<PrepBatches />);
  await screen.findByRole('button', { name: 'Edit' });
  await user.click(screen.getByRole('button', { name: 'New Batch Recipe' }));
  const form = screen.getByRole('form', { name: 'New batch recipe' });
  await user.type(within(form).getByRole('textbox', { name: 'Name' }), 'Soup for service');
  await user.type(within(form).getByRole('spinbutton', { name: 'Yield Quantity' }), '4');
  await user.type(within(form).getByRole('textbox', { name: 'Yield Unit' }), 'l');
  await user.click(within(form).getByRole('button', { name: 'Add Component' }));
  const reference = within(form).getByRole('combobox', { name: 'Component 1 reference' });
  await user.type(reference, 'Prepared');
  await user.click(await screen.findByRole('option', { name: 'Prepared stock · batch · l' }));
  await user.type(within(form).getByRole('spinbutton', { name: 'Component 1 quantity' }), '2');
  await user.click(within(form).getByRole('button', { name: 'Create Batch Recipe' }));
  expect(await within(form).findByRole('alert')).toHaveTextContent('Catalog busy. Try again.');
  await client.invalidateQueries({ queryKey: ['catalog', 'batchRecipes'] });
  expect(within(form).getByRole('textbox', { name: 'Name' })).toHaveValue('Soup for service');
  expect(reference).toHaveValue('Prepared stock · batch · l');
  await user.click(within(form).getByRole('button', { name: 'Create Batch Recipe' }));
  await waitFor(() =>
    expect(screen.queryByRole('form', { name: 'New batch recipe' })).not.toBeInTheDocument()
  );
  expect(screen.getByRole('heading', { name: 'Soup for service', level: 2 })).toBeInTheDocument();
  expect(mocked.createBatchRecipe).toHaveBeenNthCalledWith(
    2,
    expect.objectContaining({
      name: 'Soup for service',
      yield_quantity: 4,
      yield_unit: 'l',
      ingredients: [
        expect.objectContaining({
          ingredient_type: 'batch',
          reference_id: 7,
          ingredient_id: undefined,
          quantity_used: 2,
          unit: 'l',
        }),
      ],
    })
  );
});

it('allows creating the first batch from an empty library and prevents another save or cancel while it is pending', async () => {
  const user = userEvent.setup();
  mocked.getBatchRecipes.mockResolvedValue([]);
  let rejectSave!: (error: Error) => void;
  mocked.createBatchRecipe.mockImplementation(
    () =>
      new Promise((_, reject) => {
        rejectSave = reject;
      })
  );
  renderPage(<BatchRecipes />);
  await screen.findByRole('heading', { name: 'Create a batch recipe' });
  await user.click(screen.getByRole('button', { name: 'New Batch Recipe' }));
  const form = screen.getByRole('form', { name: 'New batch recipe' });
  await user.type(within(form).getByRole('textbox', { name: 'Name' }), 'First batch');
  await user.type(within(form).getByRole('spinbutton', { name: 'Yield Quantity' }), '1');
  await user.type(within(form).getByRole('textbox', { name: 'Yield Unit' }), 'kg');
  const save = within(form).getByRole('button', { name: 'Create Batch Recipe' });
  await user.click(save);
  expect(save).toBeDisabled();
  expect(within(form).getByRole('button', { name: 'Cancel' })).toBeDisabled();
  await user.click(save);
  expect(mocked.createBatchRecipe).toHaveBeenCalledTimes(1);
  rejectSave(new Error('Save unavailable'));
  expect(await within(form).findByRole('alert')).toHaveTextContent('Save unavailable');
  expect(within(form).getByRole('textbox', { name: 'Name' })).toHaveValue('First batch');
});

it('treats a successful create with a failed library refresh as a reload problem, without repeating the write', async () => {
  const user = userEvent.setup();
  mocked.createBatchRecipe.mockResolvedValue({ batch_recipe_id: 42 });
  renderPage(<PrepBatches />);
  await screen.findByRole('button', { name: 'Edit' });
  await user.click(screen.getByRole('button', { name: 'New Batch Recipe' }));
  const form = screen.getByRole('form', { name: 'New batch recipe' });
  await user.type(within(form).getByRole('textbox', { name: 'Name' }), 'Saved batch');
  await user.type(within(form).getByRole('spinbutton', { name: 'Yield Quantity' }), '1');
  await user.type(within(form).getByRole('textbox', { name: 'Yield Unit' }), 'kg');
  mocked.getBatchRecipes.mockRejectedValueOnce(new Error('Library unavailable'));
  await user.click(within(form).getByRole('button', { name: 'Create Batch Recipe' }));
  expect(
    await screen.findByRole('heading', { name: 'Batch details unavailable' })
  ).toBeInTheDocument();
  expect(screen.queryByRole('form', { name: 'New batch recipe' })).not.toBeInTheDocument();
  mocked.getBatchRecipes.mockResolvedValue([
    {
      batch_recipe_id: 42,
      name: 'Saved batch',
      yield_quantity: 1,
      yield_unit: 'kg',
      ingredients: [],
    },
  ]);
  await user.click(screen.getByRole('button', { name: 'Reload batch library' }));
  expect(await screen.findByRole('heading', { name: 'Saved batch', level: 2 })).toBeInTheDocument();
  expect(mocked.createBatchRecipe).toHaveBeenCalledTimes(1);
});
