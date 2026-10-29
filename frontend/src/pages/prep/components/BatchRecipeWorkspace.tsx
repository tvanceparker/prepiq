import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Archive, Pencil, Plus, Save } from 'lucide-react';
import { Badge, Button, Field, Notice, SelectField, Toast } from '../../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../../ui/workspace';
import type { BatchRecipe, BatchRecipeFormState } from '../../../interfaces/prep';
import { getErrorMessage } from '../../../utils/errors';
import { blankBatchRecipe, batchRecipeForm } from '../batchRecipeForm';
import { useBatchRecipeWorkspace } from '../hooks/useBatchRecipeWorkspace';
import BatchRecipeDetail from './BatchRecipeDetail';
import BatchRecipeList from './BatchRecipeList';
import BatchRecipeModal from './BatchRecipeModal';

export default function BatchRecipeWorkspace({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const data = useBatchRecipeWorkspace(selectedId);
  const recipes: BatchRecipe[] = data.recipes.data;
  const selected =
    recipes.find(item => item.batch_recipe_id === selectedId) ??
    (selectedId == null ? recipes[0] : null);
  const [draft, setDraft] = useState<BatchRecipeFormState | null>(null);
  const [newForm, setNewForm] = useState(blankBatchRecipe);
  const [createOpen, setCreateOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [unit, setUnit] = useState('all');
  const [error, setError] = useState<string | null>(null);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [message, setMessage] = useState('');
  const filtered = useMemo(
    () =>
      recipes.filter(
        item =>
          (unit === 'all' || item.yield_unit === unit) &&
          [item.name, item.description, item.yield_unit].some(value =>
            value?.toLowerCase().includes(search.trim().toLowerCase())
          )
      ),
    [recipes, unit, search]
  );
  async function save(create: boolean) {
    setError(null);
    try {
      if (create) {
        await data.create.create(newForm);
        setCreateOpen(false);
        setNewForm(blankBatchRecipe());
      } else if (draft && selected) {
        await data.update.update(selected.batch_recipe_id, draft);
        setDraft(null);
      }
      setMessage('Batch recipe saved.');
    } catch (error) {
      setError(getErrorMessage(error, 'Failed to save batch recipe.'));
    }
  }
  async function archive() {
    if (!selected) return;
    setError(null);
    try {
      await data.archive.mutateAsync(selected.batch_recipe_id);
      setConfirmArchive(false);
      setMessage('Batch recipe archived.');
    } catch (error) {
      setError(getErrorMessage(error, 'Failed to archive batch recipe.'));
    }
  }
  return (
    <Workspace>
      <WorkspaceHeader
        title={title}
        eyebrow="Catalog · Prepared stock"
        description={description}
        actions={
          <Button
            variant="primary"
            isDisabled={data.pending}
            onPress={() => {
              setError(null);
              setNewForm(blankBatchRecipe());
              setCreateOpen(true);
            }}
          >
            <Plus aria-hidden="true" />
            New Batch Recipe
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat label="Batch recipes" value={recipes.length} />
        <Stat
          label="Components"
          value={recipes.reduce((sum, item) => sum + (item.ingredients?.length ?? 0), 0)}
        />
        <Stat
          label="Average prep time"
          value={`${recipes.length ? Math.round(recipes.reduce((sum, item) => sum + (item.estimated_prep_time_minutes ?? 0), 0) / recipes.length) : 0} min`}
        />
        <Stat
          label="Yield units"
          value={new Set(recipes.map(item => item.yield_unit).filter(Boolean)).size}
        />
      </div>
      {data.recipes.loading && <Notice live>Loading batch recipes…</Notice>}
      {data.recipes.error && (
        <Notice tone="error">
          Batch recipes could not load. <Button onPress={() => void data.retry()}>Retry</Button>
        </Notice>
      )}
      <div className={s.split}>
        <Panel title="Batch library">
          <div className={s.stack}>
            <Field
              label="Search batches"
              type="search"
              value={search}
              onChange={event => setSearch(event.target.value)}
            />
            <SelectField
              label="Yield unit filter"
              value={unit}
              onChange={setUnit}
              options={[
                { id: 'all', label: 'All units' },
                ...Array.from(new Set(recipes.map(item => item.yield_unit).filter(Boolean)))
                  .sort()
                  .map(value => ({ id: value, label: value })),
              ]}
            />
            <BatchRecipeList
              recipes={filtered}
              selectedId={selected?.batch_recipe_id ?? null}
              disabled={data.pending}
              onSelect={id => {
                setSelectedId(id);
                setDraft(null);
                setError(null);
                setConfirmArchive(false);
              }}
            />
          </div>
        </Panel>
        {draft && selected ? (
          <Panel title={`Edit ${selected.name}`}>
            <form
              className={s.stack}
              onSubmit={event => {
                event.preventDefault();
                void save(false);
              }}
            >
              {error && <Notice tone="error">{error}</Notice>}
              {data.ingredients.error && (
                <Notice tone="error">
                  Ingredient options could not load. Saved references are preserved.{' '}
                  <Button onPress={() => void data.retry()}>Retry options</Button>
                </Notice>
              )}
              <BatchRecipeDetail
                recipeForm={draft}
                setRecipeForm={setDraft}
                ingredients={data.ingredients.data}
                batches={recipes}
                pending={data.pending}
              />
              <div className={s.actions}>
                <Button
                  type="button"
                  isDisabled={data.pending}
                  onPress={() => {
                    setDraft(null);
                    setError(null);
                  }}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="primary" pending={data.pending}>
                  <Save aria-hidden="true" />
                  Save Batch Recipe
                </Button>
              </div>
            </form>
          </Panel>
        ) : selected ? (
          <Panel
            title={selected.name}
            actions={
              <div className={s.actions}>
                <Button
                  isDisabled={data.pending}
                  onPress={() => {
                    setSelectedId(selected.batch_recipe_id);
                    setError(null);
                    setDraft(batchRecipeForm(selected));
                  }}
                >
                  <Pencil aria-hidden="true" />
                  Edit
                </Button>
                <Button
                  variant="danger"
                  isDisabled={data.pending || selected.is_active === false}
                  onPress={() => setConfirmArchive(true)}
                >
                  <Archive aria-hidden="true" />
                  Archive
                </Button>
              </div>
            }
          >
            <div className={s.stack}>
              {error && !createOpen && <Notice tone="error">{error}</Notice>}
              {selected.is_active === false && <Badge>Inactive</Badge>}
              <p>{selected.description || 'No description provided.'}</p>
              <div className={s.row}>
                <Badge>
                  Yield: {selected.yield_quantity ?? '—'} {selected.yield_unit}
                </Badge>
                <Badge>Prep: {selected.estimated_prep_time_minutes ?? '—'} min</Badge>
                <Badge>Shelf life: {selected.shelf_life_days ?? '—'} days</Badge>
              </div>
              {confirmArchive && (
                <Notice tone="warning">
                  Archive this batch recipe? Existing usage and inventory history remain available.
                  <div className={s.actions}>
                    <Button isDisabled={data.pending} onPress={() => setConfirmArchive(false)}>
                      Keep Batch
                    </Button>
                    <Button variant="danger" pending={data.pending} onPress={() => void archive()}>
                      Confirm Archive
                    </Button>
                  </div>
                </Notice>
              )}
              <h3>Components</h3>
              <ul className={s.list}>
                {(selected.ingredients ?? []).map((component, index) => (
                  <li key={`${component.ingredient_type}:${component.reference_id}:${index}`}>
                    <strong>
                      {component.ingredient_name ||
                        `${component.ingredient_type} #${component.reference_id}`}
                    </strong>
                    <span>
                      {component.quantity_used} {component.unit}{' '}
                      <Badge>{component.ingredient_type}</Badge>
                    </span>
                  </li>
                ))}
              </ul>
              <h3>Usage</h3>
              {data.usage.error && selectedId === selected.batch_recipe_id ? (
                <Notice tone="error">
                  Usage could not load.{' '}
                  <Button onPress={() => void data.usage.refetch()}>Retry usage</Button>
                </Notice>
              ) : data.usage.data && selectedId === selected.batch_recipe_id ? (
                <>
                  <p>
                    {data.usage.data.usage.recipe_count} recipes ·{' '}
                    {data.usage.data.usage.batch_count} parent batches ·{' '}
                    {data.usage.data.usage.prep_schedule_count} prep records ·{' '}
                    {data.usage.data.usage.inventory_lot_count} inventory lots
                  </p>
                  <ul>
                    {data.usage.data.usage.recipes.map(item => (
                      <li key={item.recipe_id}>{item.recipe_name}</li>
                    ))}
                    {data.usage.data.usage.batches.map(item => (
                      <li key={item.batch_recipe_id}>{item.batch_recipe_name}</li>
                    ))}
                  </ul>
                </>
              ) : (
                <Button onPress={() => setSelectedId(selected.batch_recipe_id)}>Show usage</Button>
              )}
              <Link to="/prep/schedule">Open Prep Schedule</Link>
            </div>
          </Panel>
        ) : (
          <EmptyState title="Create a batch recipe">
            Define the yield and components your kitchen prepares together.
          </EmptyState>
        )}
      </div>
      <BatchRecipeModal
        open={createOpen}
        onClose={() => {
          setCreateOpen(false);
          setError(null);
        }}
        form={newForm}
        setForm={setNewForm}
        ingredients={data.ingredients.data}
        batches={recipes}
        pending={data.pending}
        error={error}
        optionsError={Boolean(data.ingredients.error)}
        retryOptions={() => void data.retry()}
        onSubmit={() => void save(true)}
      />
      {message && <Toast message={message} tone="success" onClose={() => setMessage('')} />}
    </Workspace>
  );
}
