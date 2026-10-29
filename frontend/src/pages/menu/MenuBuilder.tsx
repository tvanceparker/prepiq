import { useState } from 'react';
import { Archive, ChefHat, Pencil, Plus, RotateCcw, Save } from 'lucide-react';
import { Badge, Button, Checkbox, Field, Notice, SelectField, Toast } from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import useMenuForm from './hooks/useMenuForm';
import MenuHintBox from './components/MenuHintBox';

export default function MenuBuilder() {
  const form = useMenuForm();
  const [confirmArchive, setConfirmArchive] = useState(false);
  const item = form.selectedItem;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Menu Builder"
        eyebrow="Catalog"
        description="Connect sellable menu items to the recipes your kitchen produces."
        actions={
          <Button variant="primary" isDisabled={form.saving} onPress={form.startCreate}>
            <Plus aria-hidden="true" />
            New Menu Item
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat label="Menu items" value={form.stats.totalItems} />
        <Stat label="Active" value={form.stats.activeItems} />
        <Stat label="Categories" value={form.stats.categoryCount} />
        <Stat label="Recipe links" value={form.stats.linkedRecipeCount} />
      </div>
      {form.error && (
        <Notice tone="error">
          Menu items could not load. <Button onPress={() => void form.retry()}>Retry</Button>
        </Notice>
      )}
      {form.loading && <Notice live>Loading menu…</Notice>}
      <div className={s.split}>
        <Panel title="Menu items">
          <div className={s.stack}>
            <Field
              label="Search menu items"
              type="search"
              value={form.searchQuery}
              onChange={event => form.setSearchQuery(event.target.value)}
            />
            <SelectField
              label="Sort menu"
              value={form.sortBy}
              onChange={form.setSortBy}
              options={[
                { id: 'category', label: 'Category' },
                { id: 'name', label: 'Name' },
                { id: 'recipes', label: 'Recipe count' },
              ]}
            />
            <Checkbox selected={form.showInactive} onChange={form.setShowInactive}>
              Include inactive items
            </Checkbox>
            {form.menuItems.map(entry => (
              <button
                key={entry.menu_item_id}
                type="button"
                className={s.queueButton}
                aria-pressed={form.selectedItemId === entry.menu_item_id}
                disabled={form.saving}
                onClick={() => {
                  setConfirmArchive(false);
                  form.setSelectedItemId(entry.menu_item_id);
                }}
              >
                <strong>{entry.menu_item_name}</strong>
                <span className={s.muted}>
                  {entry.category || 'Uncategorized'} · ${Number(entry.price).toFixed(2)}
                  {!entry.is_active ? ' · Inactive' : ''}
                </span>
              </button>
            ))}
            {!form.loading && !form.menuItems.length && (
              <p className={s.muted}>No matching menu items.</p>
            )}
          </div>
        </Panel>
        {form.isEditing ? (
          <Panel
            title={
              form.editorMode === 'create'
                ? 'New Menu Item'
                : `Edit ${item?.menu_item_name || 'Menu Item'}`
            }
          >
            <form
              className={s.stack}
              onSubmit={event => {
                event.preventDefault();
                void form.saveItem();
              }}
            >
              {form.actionError && <Notice tone="error">{form.actionError}</Notice>}
              <div className={s.formGrid}>
                <Field
                  label="Menu Item Name"
                  required
                  value={form.formData.menu_item_name}
                  disabled={form.saving}
                  onChange={event =>
                    form.setFormData(value => ({ ...value, menu_item_name: event.target.value }))
                  }
                />
                <Field
                  label="Price"
                  type="number"
                  min="0"
                  step="0.01"
                  required
                  value={form.formData.price}
                  disabled={form.saving}
                  onChange={event =>
                    form.setFormData(value => ({ ...value, price: event.target.value }))
                  }
                />
              </div>
              <Field
                label="Category"
                list="menu-categories"
                value={form.formData.category}
                disabled={form.saving}
                onChange={event =>
                  form.setFormData(value => ({ ...value, category: event.target.value }))
                }
              />
              <datalist id="menu-categories">
                {form.categoriesList.map(category => (
                  <option key={category} value={category} />
                ))}
              </datalist>
              <fieldset disabled={form.saving}>
                <legend>Linked Recipes</legend>
                <div className={s.stack}>
                  {form.recipesList.map(recipe => (
                    <Checkbox
                      key={recipe.recipe_id}
                      selected={form.formData.recipes.includes(recipe.recipe_id)}
                      onChange={() => form.toggleRecipe(recipe.recipe_id)}
                    >
                      {recipe.name}
                    </Checkbox>
                  ))}
                </div>
                {!form.recipesList.length && (
                  <p className={s.muted}>Create a recipe to link it to this menu item.</p>
                )}
              </fieldset>
              {form.optionsError && (
                <Notice tone="error">
                  Recipe or category options could not load.{' '}
                  <Button onPress={() => void form.retry()}>Retry options</Button>
                </Notice>
              )}
              <div className={s.actions}>
                <Button type="button" isDisabled={form.saving} onPress={form.cancelEditing}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" pending={form.saving}>
                  <Save aria-hidden="true" />
                  Save Menu Item
                </Button>
              </div>
            </form>
          </Panel>
        ) : item ? (
          <Panel
            title={item.menu_item_name}
            actions={
              <div className={s.actions}>
                <Button onPress={() => form.startEdit()} isDisabled={form.saving}>
                  <Pencil aria-hidden="true" />
                  Edit
                </Button>
                {item.is_active ? (
                  <Button
                    variant="danger"
                    isDisabled={form.saving}
                    onPress={() => setConfirmArchive(true)}
                  >
                    <Archive aria-hidden="true" />
                    Archive
                  </Button>
                ) : (
                  <Button pending={form.saving} onPress={() => void form.reactivateSelectedItem()}>
                    <RotateCcw aria-hidden="true" />
                    Reactivate
                  </Button>
                )}
              </div>
            }
          >
            <div className={s.stack}>
              {form.actionError && <Notice tone="error">{form.actionError}</Notice>}
              <div className={s.row}>
                <Badge tone={item.is_active ? 'success' : 'info'}>
                  {item.is_active ? 'Active' : 'Inactive'}
                </Badge>
                <Badge>{item.category || 'Uncategorized'}</Badge>
                <strong className={s.number}>${Number(item.price).toFixed(2)}</strong>
              </div>
              {confirmArchive && (
                <Notice tone="warning">
                  Archive this menu item? Historical sales remain available.
                  <div className={s.actions}>
                    <Button isDisabled={form.saving} onPress={() => setConfirmArchive(false)}>
                      Keep Item
                    </Button>
                    <Button
                      variant="danger"
                      pending={form.saving}
                      onPress={async () => {
                        await form.archiveSelectedItem();
                        setConfirmArchive(false);
                      }}
                    >
                      Confirm Archive
                    </Button>
                  </div>
                </Notice>
              )}
              <h3>Linked Recipes</h3>
              {item.recipes.map(recipe => (
                <details className={s.details} key={recipe.recipe_id}>
                  <summary>
                    <ChefHat aria-hidden="true" /> {recipe.recipe_name}
                  </summary>
                  <ul>
                    {recipe.ingredients.map((ingredient, index) => (
                      <li key={`${ingredient.ingredient_id}:${index}`}>
                        {ingredient.ingredient_name} — {ingredient.quantity} {ingredient.unit}
                      </li>
                    ))}
                  </ul>
                </details>
              ))}
              {!item.recipes.length && <p className={s.muted}>No recipes linked.</p>}
            </div>
          </Panel>
        ) : (
          <EmptyState title="Build your menu">
            Create a menu item, then link the recipes it uses.
          </EmptyState>
        )}
      </div>
      <MenuHintBox />
      {form.message && <Toast message={form.message} tone="success" onClose={form.clearMessage} />}
    </Workspace>
  );
}
