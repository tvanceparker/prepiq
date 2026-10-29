import { recipePayload } from './recipePayload';
import type { RecipeEditorForm } from '../../../interfaces/menu';
const draft: RecipeEditorForm = {
  recipe_name: ' Sauce ',
  instructions: 'Mix',
  ingredients: [
    { name: 'Oil', type: 'ingredient', reference_id: '7', quantity: '0.2', unit: 'l' },
    { name: 'Prepared tomato', type: 'batch', reference_id: '7', quantity: '0.5', unit: 'kg' },
    { name: 'Seasoning', type: 'recipe', reference_id: '7', quantity: '0', unit: 'portion' },
  ],
};
it('keeps raw, batch and nested recipe references separate when numeric identities overlap', () => {
  expect(recipePayload(draft)).toEqual({
    name: 'Sauce',
    description: 'Mix',
    ingredients: [
      { type: 'ingredient', reference_id: 7, quantity: 0.2, unit: 'l' },
      { type: 'batch', reference_id: 7, quantity: 0.5, unit: 'kg' },
      { type: 'recipe', reference_id: 7, quantity: 0, unit: 'portion' },
    ],
  });
});
it.each([{ quantity: 'Infinity' }, { quantity: '-1' }, { reference_id: '' }, { unit: '' }])(
  'rejects an incomplete or nonfinite component %p',
  patch => {
    expect(() =>
      recipePayload({ ...draft, ingredients: [{ ...draft.ingredients[0], ...patch }] })
    ).toThrow();
  }
);
