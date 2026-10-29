import { useContext, useState } from 'react';
import { Plus } from 'lucide-react';
import { AuthContext } from '../../contexts/AuthContext';
import { normalizeSubscriptionTier } from '../../utils/subscriptionTier';
import { Badge, Button, ModalDialog, Notice } from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import type { Ingredient } from '../../interfaces/inventory';
import useIngredientForm from './hooks/useIngredientForm';
import IngredientList from './components/IngredientList';
import IngredientDetail from './components/IngredientDetail';
const blank: Ingredient = { ingredient_id: null, name: '', unit: '', category: '', suppliers: [] };
export default function IngredientCatalog() {
  const catalog = useIngredientForm();
  const { tier } = useContext(AuthContext);
  const [creating, setCreating] = useState(false);
  const all = catalog.allIngredients;
  const covered = all.filter(item => item.suppliers?.length).length;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Ingredient Catalog"
        eyebrow="Catalog and purchasing"
        description="Keep ingredient identity, replenishment policy and physical packaging aligned."
        actions={
          <Button variant="primary" onPress={() => setCreating(true)}>
            <Plus aria-hidden="true" />
            Add Ingredient
          </Button>
        }
      />
      <Badge tone="info">
        {normalizeSubscriptionTier(tier) === 'full'
          ? 'Full workflow enabled'
          : 'Basic catalog mode'}
      </Badge>
      <div className={s.stats}>
        <Stat label="Tracked ingredients" value={all.length} />
        <Stat
          label="Categories"
          value={new Set(all.map(item => item.category).filter(Boolean)).size}
        />
        <Stat
          label="Supplier links"
          value={all.reduce((sum, item) => sum + (item.suppliers?.length || 0), 0)}
        />
        <Stat
          label="Supplier coverage"
          value={all.length ? `${Math.round((covered / all.length) * 100)}%` : '0%'}
        />
      </div>
      {catalog.error && (
        <Notice tone="error">
          Ingredients could not load. <Button onPress={() => void catalog.retry()}>Retry</Button>
        </Notice>
      )}
      {catalog.loading ? (
        <Notice live>Loading ingredients…</Notice>
      ) : (
        <div className={s.split}>
          <Panel title="Ingredients">
            <IngredientList
              ingredients={catalog.ingredients}
              filter={catalog.filter}
              setFilter={catalog.setFilter}
              onSelect={catalog.setSelectedIngredient}
              selectedId={catalog.selectedIngredient?.ingredient_id ?? null}
            />
          </Panel>
          <Panel>
            {catalog.selectedIngredient ? (
              <IngredientDetail
                key={catalog.selectedIngredient.ingredient_id}
                ingredient={catalog.selectedIngredient}
                onSave={catalog.saveIngredient}
                onDelete={catalog.removeIngredient}
              />
            ) : (
              <EmptyState title="Select an ingredient to review details">
                Supplier pricing, packaging and ordering policy are maintained here.
              </EmptyState>
            )}
          </Panel>
        </div>
      )}
      <ModalDialog
        open={creating}
        onClose={() => setCreating(false)}
        title="New Ingredient"
        wide
        pending={catalog.saving}
        actions={
          <Button onPress={() => setCreating(false)} isDisabled={catalog.saving}>
            Cancel
          </Button>
        }
      >
        <IngredientDetail
          ingredient={blank}
          forceEditable
          hideEditToggle
          onDelete={null}
          onSave={async draft => {
            await catalog.saveIngredient(draft);
            setCreating(false);
          }}
        />
      </ModalDialog>
    </Workspace>
  );
}
