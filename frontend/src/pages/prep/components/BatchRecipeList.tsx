import type { BatchRecipe } from '../../../interfaces/prep';
import { workspaceStyles as s } from '../../../ui/workspace';
export default function BatchRecipeList({
  recipes,
  selectedId,
  onSelect,
  disabled = false,
}: {
  recipes: BatchRecipe[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  disabled?: boolean;
}) {
  return (
    <div className={s.stack}>
      {recipes.map(recipe => (
        <button
          type="button"
          key={recipe.batch_recipe_id}
          className={s.queueButton}
          aria-pressed={selectedId === recipe.batch_recipe_id}
          disabled={disabled}
          onClick={() => onSelect(recipe.batch_recipe_id)}
        >
          <strong>{recipe.name}</strong>
          <span className={s.muted}>
            {recipe.yield_quantity ?? '—'} {recipe.yield_unit} · {recipe.ingredients?.length ?? 0}{' '}
            components{recipe.is_active === false ? ' · Inactive' : ''}
          </span>
        </button>
      ))}
      {!recipes.length && <p className={s.muted}>No matching batches.</p>}
    </div>
  );
}
