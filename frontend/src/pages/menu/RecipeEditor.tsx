import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Archive, Pencil, Plus, Save, Trash2 } from 'lucide-react';
import {
  Badge,
  Button,
  ComboBoxField,
  Field,
  Notice,
  SelectField,
  TextareaField,
  Toast,
} from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import useRecipeForm from './hooks/useRecipeForm';

export default function RecipeEditor() {
  const form = useRecipeForm();
  const [confirmArchive, setConfirmArchive] = useState(false);
  const recipe = form.selectedRecipe;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Recipe Editor"
        eyebrow="Catalog"
        description="Define recipes from ingredients, prepared batches and other recipes. Keep every component in its physical unit."
        actions={
          <Button variant="primary" isDisabled={form.saving} onPress={form.startCreate}>
            <Plus aria-hidden="true" />
            New Recipe
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat label="Recipes" value={form.stats.totalRecipes} />
        <Stat label="Components" value={form.stats.totalComponents} />
        <Stat label="Using prep batches" value={form.stats.batchBackedCount} />
        <Stat label="Using nested recipes" value={form.stats.nestedRecipeCount} />
      </div>
      {form.loading && <Notice live>Loading recipes…</Notice>}
      {form.error && (
        <Notice tone="error">
          Recipes could not load. <Button onPress={() => void form.retry()}>Retry</Button>
        </Notice>
      )}
      <div className={s.split}>
        <Panel title="Recipe library">
          <div className={s.stack}>
            <Field
              label="Search recipes"
              type="search"
              value={form.searchQuery}
              onChange={event => form.setSearchQuery(event.target.value)}
            />
            <SelectField
              label="Component type"
              value={form.typeFilter}
              onChange={form.setTypeFilter}
              options={[
                { id: 'all', label: 'All recipes' },
                { id: 'ingredient', label: 'Uses raw ingredients' },
                { id: 'batch', label: 'Uses prep batches' },
                { id: 'recipe', label: 'Uses nested recipes' },
              ]}
            />
            {form.recipes.map(item => (
              <button
                key={item.recipe_id}
                type="button"
                className={s.queueButton}
                aria-pressed={form.selectedRecipeId === item.recipe_id}
                disabled={form.saving}
                onClick={() => {
                  setConfirmArchive(false);
                  form.setSelectedRecipeId(item.recipe_id);
                }}
              >
                <strong>{item.name}</strong>
                <span className={s.muted}>
                  {item.ingredients.length} components
                  {item.is_active === false ? ' · Inactive' : ''}
                </span>
              </button>
            ))}
            {!form.loading && !form.recipes.length && (
              <p className={s.muted}>No matching recipes.</p>
            )}
          </div>
        </Panel>
        {form.isEditing ? (
          <Panel
            title={form.editorMode === 'create' ? 'New Recipe' : `Edit ${recipe?.name || 'Recipe'}`}
          >
            <form
              className={s.stack}
              onSubmit={event => {
                event.preventDefault();
                void form.saveRecipe();
              }}
            >
              {form.actionError && <Notice tone="error">{form.actionError}</Notice>}
              <Field
                label="Recipe Name"
                required
                value={form.formData.recipe_name}
                disabled={form.saving}
                onChange={event =>
                  form.setFormData(value => ({ ...value, recipe_name: event.target.value }))
                }
              />
              <TextareaField
                label="Instructions"
                rows={3}
                value={form.formData.instructions}
                disabled={form.saving}
                onChange={event =>
                  form.setFormData(value => ({ ...value, instructions: event.target.value }))
                }
              />
              <div className={s.between}>
                <h3>Components</h3>
                <Button type="button" isDisabled={form.saving} onPress={form.addIngredientRow}>
                  <Plus aria-hidden="true" />
                  Add Component
                </Button>
              </div>
              {form.formData.ingredients.map((component, index) => {
                const key = `${component.type}:${component.reference_id}`;
                const options = form.referenceOptions.map(option => ({
                  id: `${option.type}:${option.id}`,
                  label: `${option.name} · ${option.type}${option.unit ? ` · ${option.unit}` : ''}`,
                }));
                if (component.reference_id && !options.some(option => option.id === key))
                  options.push({
                    id: key,
                    label: `${component.name || `Reference ${component.reference_id}`} · ${component.type} (saved)`,
                  });
                return (
                  <fieldset key={index} disabled={form.saving} className={s.stack}>
                    <legend>Component {index + 1}</legend>
                    <ComboBoxField
                      label={`Component ${index + 1} reference`}
                      value={component.reference_id ? key : null}
                      onChange={id => {
                        const option = form.referenceOptions.find(
                          option => `${option.type}:${option.id}` === id
                        );
                        if (option || !id) form.applyReferenceOption(index, option ?? null);
                      }}
                      options={options}
                      disabled={form.saving}
                    />
                    <div className={s.formGrid}>
                      <Field
                        label={`Component ${index + 1} quantity`}
                        type="number"
                        min="0"
                        step="any"
                        required
                        value={component.quantity}
                        onChange={event =>
                          form.updateIngredientRow(index, 'quantity', event.target.value)
                        }
                      />
                      <Field
                        label={`Component ${index + 1} unit`}
                        required
                        value={component.unit}
                        onChange={event =>
                          form.updateIngredientRow(index, 'unit', event.target.value)
                        }
                      />
                    </div>
                    <Button
                      type="button"
                      variant="danger"
                      size="small"
                      onPress={() => form.removeIngredientRow(index)}
                    >
                      <Trash2 aria-hidden="true" />
                      Remove Component {index + 1}
                    </Button>
                  </fieldset>
                );
              })}
              {!form.formData.ingredients.length && (
                <p className={s.muted}>
                  Add the ingredients, batches or nested recipes used by this recipe.
                </p>
              )}
              {form.optionsError && (
                <Notice tone="error">
                  Some component options could not load. Saved references are preserved.{' '}
                  <Button onPress={() => void form.retry()}>Retry options</Button>
                </Notice>
              )}
              <div className={s.actions}>
                <Button type="button" isDisabled={form.saving} onPress={form.cancelEditing}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" pending={form.saving}>
                  <Save aria-hidden="true" />
                  Save Recipe
                </Button>
              </div>
            </form>
          </Panel>
        ) : recipe ? (
          <Panel
            title={recipe.name}
            actions={
              <div className={s.actions}>
                <Button onPress={() => form.startEdit()}>
                  <Pencil aria-hidden="true" />
                  Edit
                </Button>
                <Button
                  variant="danger"
                  isDisabled={form.saving || recipe.is_active === false}
                  onPress={() => setConfirmArchive(true)}
                >
                  <Archive aria-hidden="true" />
                  Archive
                </Button>
              </div>
            }
          >
            <div className={s.stack}>
              {form.actionError && <Notice tone="error">{form.actionError}</Notice>}
              {recipe.is_active === false && <Badge>Inactive</Badge>}
              <p>{recipe.description || 'No instructions provided.'}</p>
              {confirmArchive && (
                <Notice tone="warning">
                  Archive this recipe? Existing usage and history remain available.
                  <div className={s.actions}>
                    <Button isDisabled={form.saving} onPress={() => setConfirmArchive(false)}>
                      Keep Recipe
                    </Button>
                    <Button
                      variant="danger"
                      pending={form.saving}
                      onPress={async () => {
                        await form.archiveRecipe();
                        setConfirmArchive(false);
                      }}
                    >
                      Confirm Archive
                    </Button>
                  </div>
                </Notice>
              )}
              <h3>Components</h3>
              <ul className={s.list}>
                {recipe.ingredients.map((component, index) => (
                  <li key={`${component.type}:${component.reference_id}:${index}`}>
                    <strong>{component.name}</strong>
                    <span>
                      {component.quantity} {component.unit} <Badge>{component.type}</Badge>
                    </span>
                  </li>
                ))}
              </ul>
              <h3>Where this recipe is used</h3>
              {form.usageError ? (
                <Notice tone="error">
                  Usage could not load.{' '}
                  <Button onPress={() => void form.retryUsage()}>Retry usage</Button>
                </Notice>
              ) : form.usage ? (
                <>
                  <p>
                    {form.usage.usage.menu_item_count} menu items ·{' '}
                    {form.usage.usage.nested_recipe_count} parent recipes
                  </p>
                  <ul>
                    {form.usage.usage.menu_items.map(item => (
                      <li key={item.menu_item_id}>
                        {item.menu_item_name}
                        {!item.is_active ? ' (inactive)' : ''}
                      </li>
                    ))}
                    {form.usage.usage.nested_in_recipes.map(item => (
                      <li key={item.recipe_id}>
                        {item.recipe_name}
                        {!item.is_active ? ' (inactive)' : ''}
                      </li>
                    ))}
                  </ul>
                  <Link to="/menu/builder">Open Menu Builder</Link>
                </>
              ) : (
                <p className={s.muted}>Loading usage…</p>
              )}
            </div>
          </Panel>
        ) : (
          <EmptyState title="Create your first recipe">
            Start with raw ingredients, prepared batches or another recipe.
          </EmptyState>
        )}
      </div>
      {form.message && <Toast message={form.message} tone="success" onClose={form.clearMessage} />}
    </Workspace>
  );
}
