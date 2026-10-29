import { ingredientPayload, offerPayload, supplierPayload } from './catalogPayload';
import type { Ingredient } from '../../interfaces/inventory';
it('sends only supplier write fields and keeps nullable contract dates', () => {
  expect(
    supplierPayload({
      supplier_id: 9,
      name: ' Produce ',
      rating: '4.5',
      is_active: true,
      ingredients: [{ ingredient_id: 22 }],
      restaurant_id: 10,
      contract_start_date: '',
      contract_end_date: '2026-11-01',
    })
  ).toEqual({
    supplier_id: 9,
    name: 'Produce',
    rating: 4.5,
    is_active: true,
    contract_start_date: null,
    contract_end_date: '2026-11-01',
  });
});
it('preserves physical packaging and cadence without copying read-only joined fields', () => {
  expect(
    offerPayload({
      ingredient_supplier_id: 77,
      ingredient_id: 31,
      supplier_id: 9,
      unit: 'kg',
      cost_per_unit: '2.50',
      lead_time_days: '2',
      pack_size: '6',
      quantity_per_pack_item: '0.75',
      allowed_order_days: 'MON, wed',
      ingredient_name: 'Carrots',
      supplier_name: 'Produce',
    })
  ).toEqual({
    ingredient_supplier_id: 77,
    ingredient_id: 31,
    supplier_id: 9,
    unit: 'kg',
    cost_per_unit: 2.5,
    lead_time_days: 2,
    pack_size: 6,
    quantity_per_pack_item: 0.75,
    allowed_order_days: ['mon', 'wed'],
  });
});
it('does not invent an ingredient identity for a new catalog ingredient supplier row', () => {
  const draft = {
    ingredient_id: null,
    name: 'Carrots',
    unit: 'kg',
    suppliers: [
      {
        ingredient_id: null,
        supplier_id: 9,
        unit: 'kg',
        cost_per_unit: '2.5',
        lead_time_days: '2',
        pack_size: '6',
        quantity_per_pack_item: '0.75',
      },
    ],
  } as unknown as Ingredient;
  const payload = ingredientPayload(draft);
  expect(payload.ingredient_id).toBeNull();
  expect(payload.suppliers[0]).not.toHaveProperty('ingredient_id');
  expect(payload.suppliers[0]).toMatchObject({
    supplier_id: 9,
    pack_size: 6,
    quantity_per_pack_item: 0.75,
  });
});
it.each([
  ['pack_size', '0'],
  ['quantity_per_pack_item', '-2'],
  ['lead_time_days', '1.5'],
  ['cost_per_unit', 'Infinity'],
])('rejects invalid %s before a write', (field, value) => {
  expect(() =>
    offerPayload({
      ingredient_id: 31,
      supplier_id: 9,
      unit: 'kg',
      cost_per_unit: 2,
      lead_time_days: 2,
      [field]: value,
    })
  ).toThrow();
});
