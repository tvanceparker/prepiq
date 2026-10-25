import { deleteMenuItem } from './menu';
import { createPrepSchedule, updatePrepSchedule } from './prep';
import { getIngredientCostTrends } from './profitAnalytics';
import { api, post, patch, del } from './index';

jest.mock('./index', () => ({
  get: jest.fn(), post: jest.fn(), patch: jest.fn(), del: jest.fn(), api: { get: jest.fn() },
}));

it('archives menu items through the registered canonical catalog adapter', async () => {
  await deleteMenuItem(42);
  expect(del).toHaveBeenCalledWith('/dashboard/delete/42');
});

it('uses the backend prep field names and separates update identity from its body', async () => {
  const creation = { batch_recipe_id: 9, prep_date: '2026-10-22', quantity_needed: 2.5 };
  await createPrepSchedule(creation);
  expect(post).toHaveBeenCalledWith('/prep/schedule', creation);
  await updatePrepSchedule({ prep_id: 15, status: 'completed', prep_time_minutes_actual: 20, prep_batch_count: 1.5 });
  expect(patch).toHaveBeenCalledWith('/prep/schedule/15', { status: 'completed', prep_time_minutes_actual: 20, prep_batch_count: 1.5 });
});

it('serializes report array filters as repeated FastAPI query parameters', async () => {
  (api.get as jest.Mock).mockResolvedValue({ data: {} });
  await getIngredientCostTrends({ start_date: '2026-10-01', end_date: '2026-10-22', ingredient_ids: [101, 102], supplier_ids: [7] });
  const [url, options] = (api.get as jest.Mock).mock.calls[0];
  const axios = jest.requireActual('axios/dist/node/axios.cjs');
  const uri = axios.getUri({ url, ...options });
  const query = new URL(uri, 'https://example.test').searchParams;
  expect(query.getAll('ingredient_ids')).toEqual(['101', '102']);
  expect(query.getAll('supplier_ids')).toEqual(['7']);
  expect(query.has('ingredient_ids[]')).toBe(false);
});
