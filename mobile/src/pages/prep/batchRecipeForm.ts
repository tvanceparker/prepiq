import type { BatchRecipeCreate } from '../../interfaces/prep';

export interface BatchRecipeIngredientForm {
  reference_id: number | null;
  ingredient_type: 'ingredient' | 'batch';
  ingredient_name?: string;
  quantity_used: string;
  unit: string;
}

export interface BatchRecipeForm {
  name: string;
  description: string;
  yield_quantity: string;
  yield_unit: string;
  estimated_prep_time_minutes: string;
  shelf_life_days: string;
  ingredients: BatchRecipeIngredientForm[];
}

function optionalInteger(value: string): number | undefined {
  if (!value.trim()) return undefined;
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 0) throw new Error('Enter a nonnegative whole number');
  return parsed;
}

export function batchRecipePayload(form: BatchRecipeForm): BatchRecipeCreate {
  const yieldQuantity = Number(form.yield_quantity);
  if (
    !form.name.trim() ||
    !Number.isFinite(yieldQuantity) ||
    yieldQuantity <= 0 ||
    !form.yield_unit.trim() ||
    !form.ingredients.length
  ) {
    throw new Error('A batch needs a name, positive yield, yield unit and components');
  }
  const ingredients = form.ingredients.map(component => {
    const quantity = Number(component.quantity_used);
    if (
      !Number.isInteger(component.reference_id) ||
      component.reference_id == null ||
      component.reference_id <= 0 ||
      !Number.isFinite(quantity) ||
      quantity <= 0 ||
      !component.unit.trim()
    ) {
      throw new Error('Every component needs a reference, positive quantity and unit');
    }
    return {
      reference_id: component.reference_id,
      ingredient_type: component.ingredient_type,
      quantity_used: quantity,
      unit: component.unit.trim(),
    };
  });
  return {
    name: form.name.trim(),
    description: form.description.trim() || undefined,
    yield_quantity: yieldQuantity,
    yield_unit: form.yield_unit.trim(),
    estimated_prep_time_minutes: optionalInteger(form.estimated_prep_time_minutes),
    shelf_life_days: optionalInteger(form.shelf_life_days),
    ingredients,
  };
}

export function isBatchRecipeFormValid(form: BatchRecipeForm) {
  try {
    batchRecipePayload(form);
    return true;
  } catch {
    return false;
  }
}
