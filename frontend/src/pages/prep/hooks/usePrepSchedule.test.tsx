import React, { PropsWithChildren } from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { usePrepSchedules, usePrepRecommendations, useUpdatePrepSchedule } from './usePrepSchedule';
import { useBatchRecipes, useCreateBatchRecipe } from './useBatchRecipes';
import * as api from '../../../api/prep';

jest.mock('../../../api/prep', () => ({
  getPrepSchedule: jest.fn(),
  getPrepRecommendations: jest.fn(),
  createPrepSchedule: jest.fn(),
  deletePrepSchedule: jest.fn(),
  updatePrepSchedule: jest.fn(),
  getBatchRecipes: jest.fn(),
  getIngredients: jest.fn(),
  createBatchRecipe: jest.fn(),
  updateBatchRecipe: jest.fn(),
}));
const mocked = api as jest.Mocked<typeof api>;
let client: QueryClient;
const Wrapper = ({ children }: PropsWithChildren) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
);
beforeEach(() => {
  jest.resetAllMocks();
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  mocked.getPrepSchedule.mockResolvedValue([]);
  mocked.getPrepRecommendations.mockResolvedValue({
    status: 'ready',
    run_date: '2026-10-22',
    batches: [],
  });
  mocked.getBatchRecipes.mockResolvedValue([]);
});
afterEach(() => client.clear());

it('shares one canonical batch query between separate consumers', async () => {
  const { result } = renderHook(() => ({ first: useBatchRecipes(), second: useBatchRecipes() }), {
    wrapper: Wrapper,
  });
  await waitFor(() => expect(result.current.first.loading).toBe(false));
  expect(result.current.second.loading).toBe(false);
  expect(mocked.getBatchRecipes).toHaveBeenCalledTimes(1);
});

it('refreshes schedules and net prep recommendations after completed production', async () => {
  const { result } = renderHook(
    () => ({
      schedule: usePrepSchedules(),
      plan: usePrepRecommendations(),
      edit: useUpdatePrepSchedule(),
    }),
    { wrapper: Wrapper }
  );
  await waitFor(() => expect(result.current.schedule.loading).toBe(false));
  await waitFor(() => expect(result.current.plan.isLoading).toBe(false));
  mocked.updatePrepSchedule.mockResolvedValue({ success: true });
  await act(async () => {
    await result.current.edit.update({
      prep_id: 55,
      status: 'completed',
      prep_time_minutes_actual: 20,
      prep_batch_count: 1,
    });
  });
  expect(mocked.getPrepSchedule).toHaveBeenCalledTimes(2);
  expect(mocked.getPrepRecommendations).toHaveBeenCalledTimes(2);
});

it('normalizes batch form quantities before writing and refreshes the shared catalog query', async () => {
  const { result } = renderHook(
    () => ({ batches: useBatchRecipes(), create: useCreateBatchRecipe() }),
    { wrapper: Wrapper }
  );
  await waitFor(() => expect(result.current.batches.loading).toBe(false));
  mocked.createBatchRecipe.mockResolvedValue({ batch_recipe_id: 9 });
  await act(async () => {
    await result.current.create.create({
      name: 'Sauce',
      description: '',
      yield_quantity: '2',
      yield_unit: 'kg',
      estimated_prep_time_minutes: '',
      shelf_life_days: '',
      ingredients: [],
    });
  });
  const payload = JSON.parse(JSON.stringify(mocked.createBatchRecipe.mock.calls[0][0]));
  expect(payload.yield_quantity).toBe(2);
  expect(payload).not.toHaveProperty('shelf_life_days');
  expect(mocked.getBatchRecipes).toHaveBeenCalledTimes(2);
});
