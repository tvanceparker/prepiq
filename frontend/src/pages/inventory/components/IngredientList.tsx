import type { IngredientListProps } from '../../../interfaces/inventory';
import { Field } from '../../../ui/controls';
import { EmptyState, workspaceStyles as s } from '../../../ui/workspace';
import styles from '../Catalog.module.css';
export default function IngredientList({
  ingredients,
  filter,
  setFilter,
  onSelect,
  selectedId,
}: IngredientListProps) {
  return (
    <div className={s.stack}>
      <Field
        label="Search ingredients"
        type="search"
        value={filter}
        onChange={event => setFilter(event.target.value)}
      />
      <div className={styles.browser}>
        {!ingredients.length ? (
          <EmptyState title="No matching ingredients" />
        ) : (
          [...new Set(ingredients.map(item => item.category || 'Uncategorized'))]
            .sort()
            .map(category => (
              <section key={category} aria-label={category}>
                <h3 className={s.groupLabel}>{category}</h3>
                {ingredients
                  .filter(item => (item.category || 'Uncategorized') === category)
                  .map(item => (
                    <button
                      type="button"
                      key={item.ingredient_id}
                      className={s.queueButton}
                      aria-pressed={selectedId === item.ingredient_id}
                      onClick={() => onSelect(item)}
                    >
                      <strong>{item.name}</strong>
                      <span className={s.muted}>
                        {item.unit} · {item.suppliers?.length || 0} supplier options
                      </span>
                    </button>
                  ))}
              </section>
            ))
        )}
      </div>
    </div>
  );
}
