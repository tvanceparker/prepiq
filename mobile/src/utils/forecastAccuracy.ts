export function accuracyPercent(error: unknown): number | null {
  if ((typeof error !== 'number' && typeof error !== 'string') || error === '') return null;
  const value = Number(error);
  return Number.isFinite(value) ? Math.max(0, Math.min(100, 100 - value)) : null;
}

interface AccuracyObservation {
  menu_item_id: number;
  menu_item_name: string;
  date: string;
  error_percentage: number | null;
}
export function forecastAccuracySeries(rows: AccuracyObservation[]) {
  const dates = [...new Set(rows.map(row => row.date).filter(Boolean))].sort();
  const items = new Map<
    number,
    { key: number; label: string; byDate: Map<string, number | null> }
  >();
  for (const row of rows) {
    if (!items.has(row.menu_item_id))
      items.set(row.menu_item_id, {
        key: row.menu_item_id,
        label: row.menu_item_name,
        byDate: new Map(),
      });
    items.get(row.menu_item_id)!.byDate.set(row.date, accuracyPercent(row.error_percentage));
  }
  return [...items.values()].map(item => ({
    key: item.key,
    label: item.label,
    points: dates.map(date => ({ x: date, y: item.byDate.get(date) ?? null })),
  }));
}
