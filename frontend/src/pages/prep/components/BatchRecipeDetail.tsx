import type { Dispatch, SetStateAction } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import type { BatchRecipe, BatchRecipeFormState, IngredientOption } from '../../../interfaces/prep';
import { Button, ComboBoxField, Field, TextareaField } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
interface Props {
  recipeForm: BatchRecipeFormState;
  setRecipeForm: Dispatch<SetStateAction<BatchRecipeFormState>>;
  ingredients: IngredientOption[];
  batches: BatchRecipe[];
  pending?: boolean;
}
/** A batch component's kind and catalog identity travel together, including saved nested batches. */
export default function BatchRecipeDetail({
  recipeForm: form,
  setRecipeForm,
  ingredients,
  batches,
  pending,
}: Props) {
  const set = (field: keyof BatchRecipeFormState, value: string) =>
    setRecipeForm(current => ({ ...current, [field]: value }));
  const changeComponent = (
    index: number,
    patch: Partial<BatchRecipeFormState['ingredients'][number]>
  ) =>
    setRecipeForm(current => ({
      ...current,
      ingredients: current.ingredients.map((component, position) =>
        position === index ? { ...component, ...patch } : component
      ),
    }));
  const references = [
    ...ingredients.map(item => ({
      key: `ingredient:${item.ingredient_id}`,
      id: item.ingredient_id,
      type: 'ingredient' as const,
      name: item.name,
      unit: item.unit,
    })),
    ...batches
      .filter(item => item.batch_recipe_id !== form.batch_recipe_id)
      .map(item => ({
        key: `batch:${item.batch_recipe_id}`,
        id: item.batch_recipe_id,
        type: 'batch' as const,
        name: item.name,
        unit: item.yield_unit,
      })),
  ];
  return (
    <div className={s.stack}>
      <Field
        label="Name"
        autoFocus
        required
        value={form.name}
        disabled={pending}
        onChange={event => set('name', event.target.value)}
      />
      <TextareaField
        label="Description"
        rows={3}
        value={form.description}
        disabled={pending}
        onChange={event => set('description', event.target.value)}
      />
      <div className={s.formGrid}>
        <Field
          label="Yield Quantity"
          required
          type="number"
          min="0"
          step="any"
          value={form.yield_quantity}
          disabled={pending}
          onChange={event => set('yield_quantity', event.target.value)}
        />
        <Field
          label="Yield Unit"
          required
          value={form.yield_unit}
          disabled={pending}
          onChange={event => set('yield_unit', event.target.value)}
        />
        <Field
          label="Estimated Prep Time (minutes)"
          type="number"
          min="0"
          step="1"
          value={form.estimated_prep_time_minutes}
          disabled={pending}
          onChange={event => set('estimated_prep_time_minutes', event.target.value)}
        />
        <Field
          label="Shelf Life (days)"
          type="number"
          min="0"
          step="1"
          value={form.shelf_life_days}
          disabled={pending}
          onChange={event => set('shelf_life_days', event.target.value)}
        />
      </div>
      <div className={s.between}>
        <h3>Components</h3>
        <Button
          type="button"
          isDisabled={pending}
          onPress={() =>
            setRecipeForm(current => ({
              ...current,
              ingredients: [
                ...current.ingredients,
                {
                  ingredient_type: 'ingredient',
                  ingredient_id: null,
                  reference_id: null,
                  quantity_used: '',
                  unit: '',
                },
              ],
            }))
          }
        >
          <Plus aria-hidden="true" />
          Add Component
        </Button>
      </div>
      {form.ingredients.map((component, index) => {
        const id =
          component.ingredient_type === 'batch'
            ? component.reference_id
            : (component.ingredient_id ?? component.reference_id);
        const key = `${component.ingredient_type}:${id}`;
        const options = references.map(item => ({
          id: item.key,
          label: `${item.name} · ${item.type}${item.unit ? ` · ${item.unit}` : ''}`,
        }));
        if (id && !options.some(option => option.id === key))
          options.push({ id: key, label: `Saved ${component.ingredient_type} #${id}` });
        return (
          <fieldset key={index} disabled={pending} className={s.stack}>
            <legend>Component {index + 1}</legend>
            <ComboBoxField
              label={`Component ${index + 1} reference`}
              value={id ? key : null}
              disabled={pending}
              options={options}
              onChange={key => {
                const item = references.find(option => option.key === key);
                if (!item) {
                  if (!key) changeComponent(index, { ingredient_id: null, reference_id: null });
                  return;
                }
                changeComponent(index, {
                  ingredient_type: item.type,
                  ingredient_id: item.type === 'ingredient' ? item.id : null,
                  reference_id: item.id,
                  unit: item.unit ?? '',
                });
              }}
            />
            <div className={s.formGrid}>
              <Field
                label={`Component ${index + 1} quantity`}
                type="number"
                min="0"
                step="any"
                required
                value={component.quantity_used}
                onChange={event => changeComponent(index, { quantity_used: event.target.value })}
              />
              <Field
                label={`Component ${index + 1} unit`}
                required
                value={component.unit}
                onChange={event => changeComponent(index, { unit: event.target.value })}
              />
            </div>
            <Button
              type="button"
              variant="danger"
              size="small"
              onPress={() =>
                setRecipeForm(current => ({
                  ...current,
                  ingredients: current.ingredients.filter((_, position) => position !== index),
                }))
              }
            >
              <Trash2 aria-hidden="true" />
              Remove Component {index + 1}
            </Button>
          </fieldset>
        );
      })}
      {!form.ingredients.length && (
        <p className={s.muted}>
          Add raw ingredients or other prepared batches. Quantity units are kept per component.
        </p>
      )}
    </div>
  );
}
