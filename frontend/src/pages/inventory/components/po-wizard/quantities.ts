import type { IngredientCartItem } from './types';
import type { IngredientSupplierOption } from '../../../../interfaces/inventory';

export function supplierPackQuantity(supplier: IngredientSupplierOption): number {
  return supplier.pack_size * supplier.quantity_per_pack_item;
}

/** A PO line freezes physical supplier units; receiving must not multiply packs again. */
export function physicalPackQuantity(
  item: Pick<IngredientCartItem, 'qtyPacks' | 'supplier'>
): number {
  return item.qtyPacks * supplierPackQuantity(item.supplier);
}
