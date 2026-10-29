import { Pencil } from 'lucide-react';
import type { IngredientSupplier } from '../../../interfaces/inventory';
import { Badge, Button } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import styles from '../Catalog.module.css';
export function IngredientDetails({ ingredient }: { ingredient: IngredientSupplier }) {
  const fields = [
    ['Ingredient ID', ingredient.ingredient_id],
    ['Unit', ingredient.unit],
    [
      'Cost per unit',
      ingredient.cost_per_unit == null
        ? 'Unavailable'
        : `$${Number(ingredient.cost_per_unit).toFixed(2)}`,
    ],
    ['Lead time', `${ingredient.lead_time_days ?? '—'} days`],
    ['Shelf life', ingredient.shelf_life_days ?? '—'],
    ['Spoilage rate', ingredient.spoilage_rate ?? '—'],
    ['Preferred', ingredient.preferred ? 'Yes' : 'No'],
    ['Minimum order', ingredient.min_order_quantity ?? '—'],
    ['Supplier priority', ingredient.supplier_priority ?? '—'],
    ['Pack size', ingredient.pack_size ?? '—'],
    ['Quantity per pack item', ingredient.quantity_per_pack_item ?? '—'],
  ];
  return (
    <dl className={styles.definition}>
      {fields.map(([label, value]) => (
        <div key={String(label)}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
export function GroupedIngredientsAccordion({
  ingredients = [],
  onEdit,
}: {
  ingredients: IngredientSupplier[];
  onEdit: (item: IngredientSupplier) => void;
}) {
  const categories = [
    ...new Set(ingredients.map(item => item.ingredient_category || 'Uncategorized')),
  ].sort();
  if (!ingredients.length) return <p className={s.muted}>No ingredients supplied.</p>;
  return (
    <div className={s.stack}>
      {categories.map(category => (
        <details key={category} className={styles.offer}>
          <summary>
            {category}{' '}
            <Badge>
              {
                ingredients.filter(
                  item => (item.ingredient_category || 'Uncategorized') === category
                ).length
              }
            </Badge>
          </summary>
          <div className={s.stack}>
            {ingredients
              .filter(item => (item.ingredient_category || 'Uncategorized') === category)
              .map(item => (
                <details key={item.ingredient_supplier_id} className={styles.offer}>
                  <summary>{item.ingredient_name || `Ingredient #${item.ingredient_id}`}</summary>
                  <div className={s.stack}>
                    <IngredientDetails ingredient={item} />
                    <Button onPress={() => onEdit(item)}>
                      <Pencil aria-hidden="true" />
                      Edit {item.ingredient_name || 'ingredient option'}
                    </Button>
                  </div>
                </details>
              ))}
          </div>
        </details>
      ))}
    </div>
  );
}
