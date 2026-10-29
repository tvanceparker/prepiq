import type { RecipeEditorForm, RecipePayload } from '../../../interfaces/menu';
export function recipePayload(form: RecipeEditorForm): RecipePayload {
  if (!form.recipe_name.trim()) throw new Error('Recipe name is required.');
  return {
    name: form.recipe_name.trim(),
    description: form.instructions.trim(),
    ingredients: form.ingredients.map(component => {
      const reference = Number(component.reference_id);
      const quantity = Number(component.quantity);
      if (!Number.isInteger(reference) || reference <= 0)
        throw new Error('Select a catalog reference for every component.');
      if (!component.quantity.trim() || !Number.isFinite(quantity) || quantity < 0)
        throw new Error('Component quantities must be finite and non-negative.');
      if (!component.unit.trim()) throw new Error('Each component needs a unit.');
      return {
        type: component.type,
        reference_id: reference,
        quantity,
        unit: component.unit.trim(),
      };
    }),
  };
}
