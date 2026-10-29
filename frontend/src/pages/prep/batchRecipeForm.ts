import type { BatchRecipe, BatchRecipeFormState } from '../../interfaces/prep';
export const blankBatchRecipe = (): BatchRecipeFormState => ({
  name: '',
  description: '',
  yield_quantity: '',
  yield_unit: '',
  estimated_prep_time_minutes: '',
  shelf_life_days: '',
  ingredients: [],
});
export function batchRecipeForm(recipe: BatchRecipe): BatchRecipeFormState {
  return {
    batch_recipe_id: recipe.batch_recipe_id,
    name: recipe.name,
    description: recipe.description ?? '',
    yield_quantity: recipe.yield_quantity == null ? '' : String(recipe.yield_quantity),
    yield_unit: recipe.yield_unit ?? '',
    estimated_prep_time_minutes:
      recipe.estimated_prep_time_minutes == null ? '' : String(recipe.estimated_prep_time_minutes),
    shelf_life_days: recipe.shelf_life_days == null ? '' : String(recipe.shelf_life_days),
    ingredients: (recipe.ingredients ?? []).map(component => ({
      ingredient_type: component.ingredient_type ?? 'ingredient',
      ingredient_id: component.ingredient_id,
      reference_id: component.reference_id ?? component.ingredient_id ?? component.batch_recipe_id,
      quantity_used: String(component.quantity_used),
      unit: component.unit,
    })),
  };
}
