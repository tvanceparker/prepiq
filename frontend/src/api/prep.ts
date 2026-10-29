import { get, post, patch, del } from './index';
import type {
  BatchRecipe,
  BatchRecipePayload,
  BatchRecipeCreateResult,
  BatchRecipeUsageResponse,
  CreateWasteLogRequest,
  IngredientOption,
  PrepLog,
  PrepScheduleCreateRequest,
  PrepScheduleUpdateRequest,
  PrepScheduleRecord,
  WasteLog,
} from '../interfaces/prep';

// ====================== Types ======================

export interface PrepLogParams {
  start_date?: string;
  end_date?: string;
  status?: string;
  batch_recipe_id?: number;
}

export interface PrepScheduleParams {
  prep_date?: string;
}

export interface WasteLogParams {
  start_date?: string;
  end_date?: string;
  waste_type?: string;
}

// ====================== Prep Logs ======================

/**
 * Fetch prep logs (historical completed prep schedules) with optional filters
 */
export const getPrepLogs = async (params: PrepLogParams = {}): Promise<any> => {
  const query = new URLSearchParams(params as any).toString();
  return await get<PrepLog[]>(`/prep/logs${query ? `?${query}` : ''}`);
};

// ====================== Prep Schedule ======================

/**
 * Fetch prep schedule with optional query params (e.g., prep_date)
 */
export const getPrepSchedule = async (
  params: PrepScheduleParams = {}
): Promise<PrepScheduleRecord[]> => {
  const query = new URLSearchParams(params as any).toString();
  return await get<PrepScheduleRecord[]>(`/prep/schedule${query ? `?${query}` : ''}`);
};

/**
 * Create a new prep schedule
 */
export const createPrepSchedule = async (prepData: PrepScheduleCreateRequest): Promise<any> => {
  return await post('/prep/schedule', prepData);
};

/**
 * Delete a prep schedule by prep_id
 */
export const deletePrepSchedule = async (prep_id: number): Promise<any> => {
  if (!prep_id) {
    throw new Error('prep_id is required to delete prep schedule.');
  }
  return await del(`/prep/schedule/${prep_id}`);
};

/**
 * Update prep schedule by prep_id
 */
export const updatePrepSchedule = async (
  prepData: PrepScheduleUpdateRequest & { prep_id: number }
): Promise<any> => {
  if (!prepData?.prep_id) {
    throw new Error('prep_id is required to update prep schedule.');
  }
  const { prep_id, ...updates } = prepData;
  return await patch(`/prep/schedule/${prep_id}`, updates);
};

// ====================== Batch Recipes ======================

/**
 * Fetch all batch recipes
 */
export const getBatchRecipes = async (): Promise<any> => {
  return await get<BatchRecipe[]>('/prep/view_batch_recipes');
};

export const getBatchRecipeUsage = async (
  batchRecipeId: number
): Promise<BatchRecipeUsageResponse> => {
  return await get<BatchRecipeUsageResponse>(`/prep/batch_recipes/${batchRecipeId}/usage`);
};

/**
 * Create a new batch recipe
 */
export const createBatchRecipe = async (
  batchData: BatchRecipePayload
): Promise<BatchRecipeCreateResult> => {
  return await post('/prep/batch_recipes/create', batchData);
};

/**
 * Update an existing batch recipe
 */
export const updateBatchRecipe = async (
  batch_recipe_id: number,
  updateData: Partial<BatchRecipePayload>
): Promise<any> => {
  if (!batch_recipe_id) {
    throw new Error('batch_recipe_id is required to update batch recipe.');
  }
  return await patch(`/prep/batch_recipes/${batch_recipe_id}`, updateData);
};

export const deleteBatchRecipe = async (batchRecipeId: number): Promise<any> => {
  return await del(`/prep/batch_recipes/${batchRecipeId}`);
};

// ====================== Ingredients ======================

/**
 * Fetch all available ingredients
 */
export const getIngredients = async (): Promise<any> => {
  return await get<IngredientOption[]>('/prep/get_ingredients');
};

// ====================== Waste Logs ======================

/**
 * Fetch waste logs with optional filters
 */
export const getWasteLogs = async (params: WasteLogParams = {}): Promise<any> => {
  const query = new URLSearchParams(params as any).toString();
  return await get<WasteLog[]>(`/prep/waste-logs${query ? `?${query}` : ''}`);
};

/**
 * Create a manual waste log entry
 */
export const createWasteLog = async (wasteData: CreateWasteLogRequest): Promise<any> => {
  return await post('/prep/waste-logs', wasteData);
};

export const getPrepRecommendations = async (): Promise<
  import('../interfaces/prep').PrepRecommendations
> => get<import('../interfaces/prep').PrepRecommendations>('/prep/recommendations');
