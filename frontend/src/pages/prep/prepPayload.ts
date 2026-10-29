import type {
  CreateWasteLogRequest,
  PrepScheduleCreateRequest,
  PrepScheduleUpdateRequest,
} from '../../interfaces/prep';
function positive(value: string, label: string) {
  const number = Number(value);
  if (!value.trim() || !Number.isFinite(number) || number <= 0)
    throw new Error(`${label} must be positive and finite.`);
  return number;
}
export function prepCreatePayload(
  batchId: number,
  date: string,
  quantity: string
): PrepScheduleCreateRequest {
  if (!Number.isInteger(batchId) || batchId <= 0) throw new Error('Select a batch recipe.');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('Select a prep date.');
  return {
    batch_recipe_id: batchId,
    prep_date: date,
    quantity_needed: positive(quantity, 'Quantity'),
  };
}
export function prepUpdatePayload(
  id: number,
  status: 'in_progress' | 'completed',
  time: string,
  batchCount: string
): PrepScheduleUpdateRequest & { prep_id: number } {
  return {
    prep_id: id,
    status,
    prep_time_minutes_actual: status === 'completed' ? positive(time, 'Actual prep time') : null,
    prep_batch_count: status === 'completed' ? positive(batchCount, 'Batch count') : null,
  };
}
export interface WasteDraft {
  item: string | null;
  quantity: string;
  unit: string;
  wasteType: string;
  reason: string;
  notes: string;
}
export function wastePayload(draft: WasteDraft): CreateWasteLogRequest {
  const [kind, reference] = (draft.item ?? '').split(':');
  const id = Number(reference);
  if (!['ingredient', 'batch'].includes(kind) || !Number.isInteger(id) || id <= 0)
    throw new Error('Select an ingredient or a batch recipe.');
  if (!draft.unit.trim()) throw new Error('Enter the physical unit for the wasted quantity.');
  return {
    ...(kind === 'batch' ? { batch_recipe_id: id } : { ingredient_id: id }),
    quantity_wasted: positive(draft.quantity, 'Waste quantity'),
    unit: draft.unit.trim(),
    waste_type: draft.wasteType,
    reason: draft.reason,
    notes: draft.notes,
  };
}
