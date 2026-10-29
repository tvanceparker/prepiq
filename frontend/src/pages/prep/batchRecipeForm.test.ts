import { batchRecipeForm } from './batchRecipeForm';
import { batchRecipePayload } from './hooks/batchRecipePayload';
it('round-trips saved nested batch components through the editor without turning them into raw ingredients', () => {
  const form = batchRecipeForm({
    batch_recipe_id: 20,
    name: 'Soup',
    yield_quantity: 4,
    yield_unit: 'l',
    ingredients: [
      {
        ingredient_type: 'ingredient',
        ingredient_id: 7,
        reference_id: 7,
        ingredient_name: 'Stock powder',
        quantity_used: 0.2,
        unit: 'kg',
      },
      {
        ingredient_type: 'batch',
        ingredient_id: null,
        reference_id: 7,
        batch_recipe_id: 7,
        ingredient_name: 'Prepared stock',
        quantity_used: 2,
        unit: 'l',
      },
    ],
  });
  const body = batchRecipePayload(form);
  expect(body.ingredients[0]).toMatchObject({
    ingredient_type: 'ingredient',
    ingredient_id: 7,
    reference_id: 7,
    quantity_used: 0.2,
    unit: 'kg',
  });
  expect(body.ingredients[1]).toMatchObject({
    ingredient_type: 'batch',
    reference_id: 7,
    quantity_used: 2,
    unit: 'l',
  });
  expect(body.ingredients[1].ingredient_id).toBeUndefined();
  expect(body.yield_quantity).toBe(4);
});
