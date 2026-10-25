import type {
  BatchRecipe,
  BatchRecipeCreate,
  BatchRecipeUpdate,
  Ingredient,
  PrepLog,
  PrepLogParams,
  PrepScheduleCreate,
  PrepScheduleItem,
  PrepScheduleParams,
  PrepScheduleUpdate,
  WasteLog,
  WasteLogCreate,
  WasteLogParams,
} from '../interfaces/prep';
import { del, get, patch, post } from './index';

// =============================================================================
// Prep Schedule
// =============================================================================

interface PrepScheduleRow extends Omit<PrepScheduleItem, 'scheduled_date' | 'quantity_to_prep'> {
  prep_date: string;
  quantity_needed: number;
}

function scheduleItem(row: PrepScheduleRow): PrepScheduleItem {
  return { ...row, scheduled_date: row.prep_date, quantity_to_prep: row.quantity_needed };
}

export const getPrepSchedule = async (
  params: PrepScheduleParams = {}
): Promise<PrepScheduleItem[]> => {
  const query = new URLSearchParams(params as any).toString();
  const rows = await get<PrepScheduleRow[]>(`/prep/schedule${query ? `?${query}` : ''}`);
  return rows.map(scheduleItem);
};

export const createPrepSchedule = async (
  prepData: PrepScheduleCreate
): Promise<PrepScheduleItem> => {
  const row = await post<PrepScheduleRow>('/prep/schedule', {
    batch_recipe_id: prepData.batch_recipe_id,
    prep_date: prepData.scheduled_date,
    quantity_needed: prepData.quantity_to_prep,
    prep_batch_count: prepData.prep_batch_count,
    assigned_employee_id: prepData.assigned_employee_id,
  });
  return scheduleItem(row);
};

export const updatePrepSchedule = async (
  prepData: PrepScheduleUpdate
): Promise<{ prep_id: number; status: PrepScheduleItem['status']; message?: string }> => {
  if (!prepData?.prep_id) {
    throw new Error('prep_id is required to update prep schedule.');
  }
  return patch(`/prep/schedule/${prepData.prep_id}`, {
    status: prepData.status,
    prep_time_minutes_actual: prepData.prep_time_minutes_actual,
    prep_batch_count: prepData.prep_batch_count,
  });
};

export const deletePrepSchedule = async (prep_id: number): Promise<void> => {
  if (!prep_id) {
    throw new Error('prep_id is required to delete prep schedule.');
  }
  return del<void>(`/prep/schedule/${prep_id}`);
};

// =============================================================================
// Prep Logs
// =============================================================================

export const getPrepLogs = async (params: PrepLogParams = {}): Promise<PrepLog[]> => {
  const query = new URLSearchParams(params as any).toString();
  return get<PrepLog[]>(`/prep/logs${query ? `?${query}` : ''}`);
};

// =============================================================================
// Batch Recipes
// =============================================================================

export const getBatchRecipes = async (): Promise<BatchRecipe[]> => {
  return get<BatchRecipe[]>('/prep/view_batch_recipes');
};

export const createBatchRecipe = async (batchData: BatchRecipeCreate): Promise<unknown> => {
  return post<any>('/prep/batch_recipes/create', batchData);
};

export const updateBatchRecipe = async (
  batch_recipe_id: number,
  updateData: BatchRecipeUpdate
): Promise<unknown> => {
  if (!batch_recipe_id) {
    throw new Error('batch_recipe_id is required to update batch recipe.');
  }
  return patch<any>(`/prep/batch_recipes/${batch_recipe_id}`, updateData);
};

export const deleteBatchRecipe = async (batch_recipe_id: number): Promise<void> => {
  if (!batch_recipe_id) {
    throw new Error('batch_recipe_id is required to delete batch recipe.');
  }
  return del<void>(`/prep/batch_recipes/${batch_recipe_id}`);
};

// =============================================================================
// Ingredients (for prep forms)
// =============================================================================

export const getIngredients = async (): Promise<Ingredient[]> => {
  return get<Ingredient[]>('/prep/get_ingredients');
};

// =============================================================================
// Waste Logs
// =============================================================================

export const getWasteLogs = async (params: WasteLogParams = {}): Promise<WasteLog[]> => {
  const query = new URLSearchParams(params as any).toString();
  const rows = await get<WasteLog[]>(`/prep/waste-logs${query ? `?${query}` : ''}`);
  return rows.map(row => ({ ...row, waste_log_id: row.usage_id, created_at: row.waste_date }));
};

export const createWasteLog = async (
  wasteData: WasteLogCreate
): Promise<{ report_id: number; request_key: string; message: string }> => {
  return post<{ report_id: number; request_key: string; message: string }>(
    '/prep/waste-logs',
    wasteData
  );
};

export const getPrepRecommendations = async (): Promise<
  import('../interfaces/prep').PrepRecommendations
> => get<import('../interfaces/prep').PrepRecommendations>('/prep/recommendations');
