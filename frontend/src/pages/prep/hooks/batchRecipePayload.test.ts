import { batchRecipePayload } from './batchRecipePayload';
import type { BatchRecipeFormState } from '../../../interfaces/prep';

const draft: BatchRecipeFormState = {
  name: 'Sauce',
  description: '',
  yield_quantity: '2.5',
  yield_unit: 'kg',
  estimated_prep_time_minutes: '',
  shelf_life_days: '',
  ingredients: [
    {
      ingredient_type: 'ingredient',
      ingredient_id: 101,
      reference_id: 101,
      quantity_used: '0.5',
      unit: 'kg',
    },
  ],
};

it('sends numeric quantities and omits blank optional numeric inputs', () => {
  const payload = JSON.parse(JSON.stringify(batchRecipePayload(draft)));
  expect(payload.yield_quantity).toBe(2.5);
  expect(payload.ingredients[0].quantity_used).toBe(0.5);
  expect(payload).not.toHaveProperty('estimated_prep_time_minutes');
  expect(payload).not.toHaveProperty('shelf_life_days');
  expect(
    batchRecipePayload({ ...draft, ingredients: [{ ...draft.ingredients[0], quantity_used: '0' }] })
      .ingredients[0].quantity_used
  ).toBe(0);
});

it('uses a newly selected ingredient identity instead of the old persisted reference', () => {
  const payload = batchRecipePayload({
    ...draft,
    ingredients: [{ ...draft.ingredients[0], ingredient_id: 102 }],
  });
  expect(payload.ingredients[0].reference_id).toBe(102);
});

it('preserves nested batch references and rejects nonfinite quantities', () => {
  const payload = batchRecipePayload({
    ...draft,
    ingredients: [{ ingredient_type: 'batch', reference_id: 55, quantity_used: '0.2', unit: 'kg' }],
  });
  expect(payload.ingredients[0]).toMatchObject({
    ingredient_type: 'batch',
    reference_id: 55,
    quantity_used: 0.2,
  });
  expect(() => batchRecipePayload({ ...draft, yield_quantity: 'Infinity' })).toThrow(
    'Yield quantity must be positive.'
  );
});
