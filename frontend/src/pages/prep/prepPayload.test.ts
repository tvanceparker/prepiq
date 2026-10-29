import { prepCreatePayload, prepUpdatePayload, wastePayload } from './prepPayload';
it('writes physical prep output and actual production counts without substituting yield or ingredient IDs', () => {
  expect(prepCreatePayload(23, '2026-10-28', '2.75')).toEqual({
    batch_recipe_id: 23,
    prep_date: '2026-10-28',
    quantity_needed: 2.75,
  });
  expect(prepUpdatePayload(81, 'completed', '20', '1.5')).toEqual({
    prep_id: 81,
    status: 'completed',
    prep_time_minutes_actual: 20,
    prep_batch_count: 1.5,
  });
  expect(prepUpdatePayload(81, 'in_progress', '', '')).toMatchObject({
    prep_time_minutes_actual: null,
    prep_batch_count: null,
  });
});
it.each(['', 'Infinity', '-1', '0'])(
  'does not submit invalid production or waste quantity %p',
  quantity => {
    expect(() => prepCreatePayload(23, '2026-10-28', quantity)).toThrow();
    expect(() => prepUpdatePayload(81, 'completed', '20', quantity)).toThrow();
    expect(() =>
      wastePayload({
        item: 'batch:23',
        quantity,
        unit: 'kg',
        wasteType: 'waste',
        reason: 'damaged',
        notes: '',
      })
    ).toThrow();
  }
);
it('identifies raw ingredients and prepared batches explicitly and requires a real unit', () => {
  const draft = {
    item: 'batch:23',
    quantity: '0.4',
    unit: 'kg',
    wasteType: 'spoilage',
    reason: 'expired',
    notes: 'Back shelf',
  };
  expect(wastePayload(draft)).toEqual({
    batch_recipe_id: 23,
    quantity_wasted: 0.4,
    unit: 'kg',
    waste_type: 'spoilage',
    reason: 'expired',
    notes: 'Back shelf',
  });
  expect(wastePayload({ ...draft, item: 'ingredient:23' })).toHaveProperty('ingredient_id', 23);
  expect(wastePayload(draft)).not.toHaveProperty('ingredient_id');
  expect(() => wastePayload({ ...draft, unit: '' })).toThrow('physical unit');
});
