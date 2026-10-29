export interface ChartValue {
  label: string;
  value: number;
}

/** Text alternatives use plotted observations, never synthetic performance signals. */
export function chartSummary(values: ChartValue[], unit = ''): string {
  const valid = values.filter(value => Number.isFinite(value.value));
  if (!valid.length) return 'No plotted values available.';
  const format = (value: number) =>
    `${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}${unit}`;
  const last = valid[valid.length - 1];
  return `${valid.length} values. Range ${format(Math.min(...valid.map(value => value.value)))} to ${format(Math.max(...valid.map(value => value.value)))}. Latest ${last.label}: ${format(last.value)}.`;
}

export interface TreemapCell extends ChartValue {
  x: number;
  y: number;
  width: number;
  height: number;
  index: number;
}
export function layoutTreemap(values: ChartValue[], width: number, height: number): TreemapCell[] {
  const input = values
    .filter(row => Number.isFinite(row.value) && row.value > 0)
    .map((row, index) => ({ ...row, index }))
    .sort((a, b) => b.value - a.value);
  if (!input.length || width <= 0 || height <= 0) return [];
  function split(rows: typeof input, x: number, y: number, w: number, h: number): TreemapCell[] {
    if (rows.length === 1) return [{ ...rows[0], x, y, width: w, height: h }];
    const total = rows.reduce((sum, row) => sum + row.value, 0);
    let boundary = 1,
      first = rows[0].value;
    while (boundary < rows.length - 1 && first < total / 2) first += rows[boundary++].value;
    const ratio = first / total;
    return w >= h
      ? [
          ...split(rows.slice(0, boundary), x, y, w * ratio, h),
          ...split(rows.slice(boundary), x + w * ratio, y, w * (1 - ratio), h),
        ]
      : [
          ...split(rows.slice(0, boundary), x, y, w, h * ratio),
          ...split(rows.slice(boundary), x, y + h * ratio, w, h * (1 - ratio)),
        ];
  }
  return split(input, 0, 0, width, height);
}
