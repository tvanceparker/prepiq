import { fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import PrepSchedule from './PrepSchedule';
import * as api from '../../api/prep';
jest.mock('../../api/prep', () => ({
  getPrepSchedule: jest.fn(),
  getPrepRecommendations: jest.fn(),
  getBatchRecipes: jest.fn(),
  createPrepSchedule: jest.fn(),
  updatePrepSchedule: jest.fn(),
  deletePrepSchedule: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.getBatchRecipes.mockResolvedValue([
    { batch_recipe_id: 7, name: 'Soup', yield_quantity: 4, yield_unit: 'l' },
  ]);
  mocked.getPrepSchedule.mockResolvedValue([
    {
      prep_id: 81,
      batch_recipe_id: 7,
      batch_recipe_name: 'Soup',
      prep_date: '2026-10-28',
      quantity_needed: 6,
      quantity_prepped: 0,
      prep_batch_count: null,
      estimated_time: 20,
      actual_time: null,
      status: 'scheduled',
    },
  ]);
  mocked.getPrepRecommendations.mockResolvedValue({
    run_date: '2026-10-27',
    status: 'review',
    review_required: true,
    batches: [
      {
        forecast_date: '2026-10-28',
        batch_recipe_id: 7,
        gross_quantity: 10,
        usable_stock: 2,
        scheduled_quantity: 6,
        additional_quantity: 2,
        additional_batch_count: 0.5,
        unit: 'l',
        review_required: false,
      },
    ],
  });
});
afterEach(() => client.clear());
it('blocks unreviewed recommendations and keeps completion input visible after a rejected stock mutation', async () => {
  mocked.updatePrepSchedule.mockRejectedValueOnce(
    new Error('Insufficient stock. Review inventory.')
  );
  render(
    <QueryClientProvider client={client}>
      <PrepSchedule />
    </QueryClientProvider>
  );
  expect(await screen.findByRole('button', { name: 'Plan prep' })).toBeDisabled();
  fireEvent.click(await screen.findByRole('button', { name: 'Update Soup prep 81' }));
  const dialog = await screen.findByRole('dialog');
  fireEvent.click(within(dialog).getByRole('button', { name: /Status/ }));
  fireEvent.click(await screen.findByRole('option', { name: 'Completed' }));
  fireEvent.change(within(dialog).getByRole('spinbutton', { name: 'Actual Prep Time (minutes)' }), {
    target: { value: '20' },
  });
  fireEvent.change(within(dialog).getByRole('spinbutton', { name: 'Completed Batch Count' }), {
    target: { value: '1.5' },
  });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Update Prep Schedule' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('Insufficient stock');
  expect(within(dialog).getByRole('spinbutton', { name: 'Completed Batch Count' })).toHaveValue(
    1.5
  );
  expect(mocked.updatePrepSchedule).toHaveBeenCalledWith(
    {
      prep_id: 81,
      status: 'completed',
      prep_time_minutes_actual: 20,
      prep_batch_count: 1.5,
    },
    expect.any(Object) // TanStack Query supplies mutation context as the second argument.
  );
});
