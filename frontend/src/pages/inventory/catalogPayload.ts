import type { Ingredient } from '../../interfaces/inventory';

const supplierFields = [
  'name',
  'type',
  'region',
  'contact_info',
  'rating',
  'website',
  'is_active',
  'supplier_feedback',
  'contract_status',
  'contract_start_date',
  'contract_end_date',
];
const offerFields = [
  'ingredient_id',
  'supplier_id',
  'unit',
  'cost_per_unit',
  'lead_time_days',
  'spoilage_rate',
  'shelf_life_days',
  'preferred',
  'min_order_quantity',
  'supplier_priority',
  'pack_size',
  'quantity_per_pack_item',
  'review_period_days',
  'order_schedule_anchor_date',
  'order_schedule_type',
  'allowed_order_days',
  'allowed_delivery_days',
  'cadence_source',
  'cadence_confidence_score',
];
const offerNumbers = [
  'cost_per_unit',
  'lead_time_days',
  'spoilage_rate',
  'shelf_life_days',
  'min_order_quantity',
  'supplier_priority',
  'pack_size',
  'quantity_per_pack_item',
  'review_period_days',
  'cadence_confidence_score',
];
const integers = new Set([
  'ingredient_id',
  'supplier_id',
  'lead_time_days',
  'shelf_life_days',
  'min_order_quantity',
  'supplier_priority',
  'pack_size',
  'review_period_days',
]);
const pick = (data: Record<string, any>, keys: string[]) =>
  Object.fromEntries(keys.filter(key => key in data).map(key => [key, data[key]]));
function number(value: unknown, label: string, required = false) {
  if (value == null || value === '') {
    if (required) throw new Error(`${label} is required.`);
    return null;
  }
  const result = Number(value);
  if (!Number.isFinite(result) || result < 0 || (integers.has(label) && !Number.isInteger(result)))
    throw new Error(
      `${label.replaceAll('_', ' ')} must be a valid nonnegative ${integers.has(label) ? 'whole number' : 'number'}.`
    );
  return result;
}
export function supplierPayload(draft: Record<string, any>) {
  const payload = pick(draft, supplierFields);
  if (!String(payload.name || '').trim()) throw new Error('Supplier name is required.');
  payload.name = String(payload.name).trim();
  if ('rating' in payload) {
    payload.rating = number(payload.rating, 'rating');
    if (payload.rating > 5) throw new Error('Rating must be between 0 and 5.');
  }
  for (const key of ['contract_start_date', 'contract_end_date'])
    if (payload[key] === '') payload[key] = null;
  if (draft.supplier_id != null) payload.supplier_id = draft.supplier_id;
  return payload;
}
export function offerPayload(draft: Record<string, any>, requireIngredient = true) {
  const payload = pick(draft, offerFields);
  if (requireIngredient) payload.ingredient_id = number(draft.ingredient_id, 'ingredient_id', true);
  payload.supplier_id = number(draft.supplier_id, 'supplier_id', true);
  if ((requireIngredient && !payload.ingredient_id) || !payload.supplier_id)
    throw new Error('Choose an ingredient and supplier.');
  if (!String(payload.unit || '').trim()) throw new Error('A supplier unit is required.');
  payload.unit = String(payload.unit).trim();
  for (const key of offerNumbers)
    if (key in payload)
      payload[key] = number(payload[key], key, key === 'cost_per_unit' || key === 'lead_time_days');
  for (const key of ['pack_size', 'quantity_per_pack_item'])
    if (payload[key] != null && payload[key] <= 0)
      throw new Error('Packaging quantities must be positive.');
  if (payload.cadence_confidence_score != null && payload.cadence_confidence_score > 1)
    throw new Error('Cadence confidence must be between 0 and 1.');
  for (const key of ['allowed_order_days', 'allowed_delivery_days'])
    if (typeof payload[key] === 'string')
      payload[key] = payload[key]
        .split(',')
        .map((item: string) => item.trim().toLowerCase())
        .filter(Boolean);
  for (const key of ['order_schedule_type', 'cadence_source', 'order_schedule_anchor_date'])
    if (payload[key] === '') payload[key] = null;
  if (draft.ingredient_supplier_id != null)
    payload.ingredient_supplier_id = draft.ingredient_supplier_id;
  return payload;
}
export function ingredientPayload(draft: Ingredient) {
  if (!draft.name?.trim() || !draft.unit?.trim())
    throw new Error('Ingredient name and base unit are required.');
  const payload = pick(draft, [
    'ingredient_id',
    'name',
    'unit',
    'category',
    'policy_type',
    'policy_assignment_mode',
    'target_service_level',
    'service_level_z',
    'policy_override_reason',
  ]);
  payload.name = draft.name.trim();
  payload.unit = draft.unit.trim();
  for (const key of ['target_service_level', 'service_level_z'])
    if (key in payload) payload[key] = number(payload[key], key);
  payload.suppliers = (draft.suppliers || []).map(offer => offerPayload(offer, false));
  // The catalog writer supplies and validates the parent identity.
  payload.suppliers = payload.suppliers.map(({ ingredient_id, ...offer }) => offer);
  return payload;
}
