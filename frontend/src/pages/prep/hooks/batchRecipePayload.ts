import type { BatchRecipeFormState, BatchRecipePayload } from '../../../interfaces/prep';

function finiteQuantity(value: string | number, label: string, positive = true) {
  const quantity = Number(value);
  if (value === '' || !Number.isFinite(quantity) || quantity < 0 || (positive && quantity === 0)) {
    throw new Error(`${label} must be ${positive ? 'positive' : 'non-negative'}.`);
  }
  return quantity;
}

function optionalInteger(value: string | number | null | undefined, label: string) {
  if (value == null || value === '') return undefined;
  const result = Number(value);
  if (!Number.isFinite(result) || !Number.isInteger(result)) {
    throw new Error(`${label} must be a whole number.`);
  }
  return result;
}

/** Convert text inputs once at the form boundary; blank optional ints are omitted. */
export function batchRecipePayload(
  form: BatchRecipeFormState | BatchRecipePayload
): BatchRecipePayload {
  return {
    name: form.name,
    description: form.description,
    yield_quantity: finiteQuantity(form.yield_quantity, 'Yield quantity'),
    yield_unit: form.yield_unit,
    estimated_prep_time_minutes: optionalInteger(form.estimated_prep_time_minutes, 'Prep time'),
    shelf_life_days: optionalInteger(form.shelf_life_days, 'Shelf life'),
    ingredients: form.ingredients.map(ingredient => {
      const ingredientType = ingredient.ingredient_type ?? 'ingredient';
      return {
        ingredient_type: ingredientType,
        ingredient_id:
          ingredientType === 'ingredient' ? (ingredient.ingredient_id ?? undefined) : undefined,
        reference_id:
          ingredientType === 'ingredient'
            ? (ingredient.ingredient_id ?? ingredient.reference_id ?? undefined)
            : (ingredient.reference_id ?? undefined),
        quantity_used: finiteQuantity(ingredient.quantity_used, 'Component quantity', false),
        unit: ingredient.unit,
      };
    }),
  };
}
