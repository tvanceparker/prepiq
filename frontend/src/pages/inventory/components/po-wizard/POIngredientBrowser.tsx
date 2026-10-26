import type {
  IngredientStockLevel,
  IngredientSupplierOption,
} from '../../../../interfaces/inventory';
import type { IngredientCartItem } from './types';
import { Button, Field, ComboBoxField, SelectField } from '../../../../ui/controls';
import { Panel, EmptyState, workspaceStyles as s } from '../../../../ui/workspace';
import { DataTable } from '../../../../ui/DataTable';
import { physicalPackQuantity, supplierPackQuantity } from './quantities';

interface POIngredientBrowserProps {
  stockLevels: IngredientStockLevel[];
  stockLoading: boolean;
  selectedIngredient: IngredientStockLevel | null;
  setSelectedIngredient: (ing: IngredientStockLevel | null) => void;
  ingredientSuppliers: IngredientSupplierOption[];
  suppliersLoading: boolean;
  ingredientSupplier: IngredientSupplierOption | null;
  setIngredientSupplier: (sup: IngredientSupplierOption | null) => void;
  ingredientQty: number;
  setIngredientQty: (qty: number) => void;
  cartItems: IngredientCartItem[];
  onAddToCart: (item: IngredientCartItem) => void;
  onUpdateCartItemQty: (ingredientId: number, supplierId: number, qtyPacks: number) => void;
  onRemoveCartItem: (ingredientId: number, supplierId: number) => void;
}

export default function POIngredientBrowser({
  stockLevels,
  stockLoading,
  selectedIngredient,
  setSelectedIngredient,
  ingredientSuppliers,
  suppliersLoading,
  ingredientSupplier,
  setIngredientSupplier,
  ingredientQty,
  setIngredientQty,
  cartItems,
  onAddToCart,
  onUpdateCartItemQty,
  onRemoveCartItem,
}: POIngredientBrowserProps) {
  const priority = { critical: 0, low: 1, warning: 2, ok: 3, unavailable: 4 };
  const sorted = [...stockLevels].sort((a, b) => priority[a.status] - priority[b.status]);
  return (
    <div className={s.stack}>
      <div className={s.grid}>
        <Panel title="Browse ingredients" description="Search stock and choose an ingredient.">
          {stockLoading ? (
            <p role="status">Loading ingredients…</p>
          ) : (
            <ComboBoxField
              label="Ingredient to order"
              value={selectedIngredient ? String(selectedIngredient.ingredient_id) : null}
              onChange={value => {
                setSelectedIngredient(
                  stockLevels.find(item => item.ingredient_id === Number(value)) || null
                );
                setIngredientSupplier(null);
                setIngredientQty(1);
              }}
              options={sorted.map(item => ({
                id: String(item.ingredient_id),
                label: `${item.ingredient_name} · ${item.current_stock} ${item.unit} · ${item.status}`,
              }))}
            />
          )}
        </Panel>
        <Panel
          title="Supplier and packs"
          description="Pack quantity converts to the physical amount sent to purchasing."
        >
          <div className={s.stack}>
            {suppliersLoading ? (
              <p role="status">Loading suppliers…</p>
            ) : selectedIngredient ? (
              ingredientSuppliers.length ? (
                <>
                  <SelectField
                    label="Supplier"
                    value={
                      ingredientSupplier ? String(ingredientSupplier.ingredient_supplier_id) : null
                    }
                    onChange={value =>
                      setIngredientSupplier(
                        ingredientSuppliers.find(
                          item => item.ingredient_supplier_id === Number(value)
                        ) || null
                      )
                    }
                    options={ingredientSuppliers.map(item => ({
                      id: String(item.ingredient_supplier_id),
                      label: `${item.supplier_name}${item.is_preferred ? ' · Preferred' : ''} · $${item.unit_price.toFixed(2)}/${item.unit}`,
                    }))}
                  />
                  <Field
                    label="Number of packs"
                    type="number"
                    min="1"
                    step="1"
                    value={ingredientQty}
                    onChange={event =>
                      setIngredientQty(Math.max(1, Math.floor(Number(event.target.value)) || 1))
                    }
                  />
                  {ingredientSupplier && (
                    <p className={s.muted}>
                      {ingredientSupplier.pack_size} × {ingredientSupplier.quantity_per_pack_item}{' '}
                      {ingredientSupplier.unit} per pack · {ingredientSupplier.lead_time_days} day
                      lead · Minimum {ingredientSupplier.min_order_quantity}{' '}
                      {ingredientSupplier.unit}.
                    </p>
                  )}
                  <Button
                    onPress={() => {
                      if (selectedIngredient && ingredientSupplier)
                        onAddToCart({
                          ingredient: selectedIngredient,
                          supplier: ingredientSupplier,
                          qtyPacks: ingredientQty,
                        });
                    }}
                    isDisabled={!ingredientSupplier}
                  >
                    Add to draft
                  </Button>
                </>
              ) : (
                <EmptyState title="No suppliers for this ingredient">
                  Configure a supplier in the ingredient catalog before ordering.
                </EmptyState>
              )
            ) : (
              <p className={s.muted}>Choose an ingredient to compare suppliers.</p>
            )}
          </div>
        </Panel>
      </div>
      <Panel title="Draft lines" flush>
        <DataTable
          label="Ingredient draft"
          data={cartItems}
          getRowId={item => `${item.ingredient.ingredient_id}-${item.supplier.supplier_id}`}
          columns={[
            {
              id: 'ingredient',
              header: 'Ingredient',
              accessorFn: item => item.ingredient.ingredient_name,
              size: 200,
            },
            {
              id: 'supplier',
              header: 'Supplier',
              accessorFn: item => item.supplier.supplier_name,
              size: 180,
            },
            {
              id: 'packs',
              header: 'Packs',
              accessorFn: item => item.qtyPacks,
              size: 170,
              cell: ({ row }) => (
                <Field
                  label={`Packs of ${row.original.ingredient.ingredient_name}`}
                  type="number"
                  min="1"
                  step="1"
                  value={row.original.qtyPacks}
                  onChange={event =>
                    onUpdateCartItemQty(
                      row.original.ingredient.ingredient_id,
                      row.original.supplier.supplier_id,
                      Number(event.target.value)
                    )
                  }
                />
              ),
            },
            {
              id: 'physical',
              header: 'Physical quantity',
              accessorFn: item => `${physicalPackQuantity(item)} ${item.supplier.unit}`,
              size: 200,
              cell: ({ row }) => (
                <div>
                  {physicalPackQuantity(row.original)} {row.original.supplier.unit}
                  <p className={s.muted}>{supplierPackQuantity(row.original.supplier)} per pack</p>
                </div>
              ),
            },
            {
              id: 'total',
              header: 'Line total',
              accessorFn: item => physicalPackQuantity(item) * item.supplier.unit_price,
              size: 130,
              cell: ({ getValue }) => `$${Number(getValue()).toFixed(2)}`,
            },
            {
              id: 'remove',
              header: 'Remove',
              size: 130,
              enableSorting: false,
              enableColumnFilter: false,
              cell: ({ row }) => (
                <Button
                  size="small"
                  variant="danger"
                  onPress={() =>
                    onRemoveCartItem(
                      row.original.ingredient.ingredient_id,
                      row.original.supplier.supplier_id
                    )
                  }
                >
                  Remove line
                </Button>
              ),
            },
          ]}
          emptyMessage="Add an ingredient and supplier to start the draft."
          search={false}
          filterable={false}
        />
      </Panel>
    </div>
  );
}
