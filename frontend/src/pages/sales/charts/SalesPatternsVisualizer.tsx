import React, { useMemo, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { Button } from '../../../ui/controls';
import ReportChart from '../components/ReportChart';
import styles from '../Reports.module.css';
export default function SalesPatternsVisualizer({ data }) {
  const [view, setView] = useState('bar-category');
  const byItem = useMemo(() => data?.by_menu_item || [], [data]);
  const byCategory = useMemo(() => data?.by_category || [], [data]);
  const dates = Array.from(new Set<string>(byItem.map(row => row.date))).sort();
  const names = Array.from(new Set<string>(byItem.map(row => row.menu_item_name)));
  const grouped: Record<string, number> = {};
  (view === 'bar-category' ? byCategory : byItem).forEach(row => {
    const name = view === 'bar-category' ? row.category : row.menu_item_name;
    grouped[name] = (grouped[name] || 0) + Number(row.value);
  });
  const rows = Object.entries(grouped).map(([name, value]) => ({ name, value }));
  return (
    <div className={styles.stack}>
      <div className={styles.row}>
        {[
          ['bar-category', 'Category'],
          ['bar-item', 'Menu Item'],
          ['heatmap', 'Heatmap'],
        ].map(([key, label]) => (
          <Button key={key} size="small" aria-pressed={view === key} onPress={() => setView(key)}>
            {label}
          </Button>
        ))}
      </div>
      {!byItem.length && !byCategory.length ? (
        <p>No sales heatmap data available.</p>
      ) : view !== 'heatmap' ? (
        <ReportChart
          label={`Sales by ${view === 'bar-category' ? 'category' : 'menu item'}`}
          data={rows}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows}>
              <CartesianGrid stroke="var(--ui-border)" />
              <XAxis
                dataKey="name"
                stroke="var(--ui-muted)"
                angle={-20}
                textAnchor="end"
                height={70}
                interval={0}
              />
              <YAxis stroke="var(--ui-muted)" />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--ui-surface)',
                  color: 'var(--ui-text)',
                  borderColor: 'var(--ui-border)',
                }}
              />
              <Bar isAnimationActive={false} dataKey="value" fill="var(--ui-chart-1)" />
            </BarChart>
          </ResponsiveContainer>
        </ReportChart>
      ) : (
        <div
          className={styles.tableScroll}
          role="region"
          aria-label="Sales heatmap table"
          tabIndex={0}
        >
          <table className={styles.table}>
            <caption>
              Sales by menu item and date. Shading is relative to each item's largest value.
            </caption>
            <thead>
              <tr>
                <th scope="col">Menu Item</th>
                {dates.map(date => (
                  <th key={date} scope="col">
                    {date}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {names.map(name => {
                const values = dates.map(date =>
                  Number(
                    byItem.find(row => row.menu_item_name === name && row.date === date)?.value || 0
                  )
                );
                const max = Math.max(...values);
                return (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    {values.map((value, index) => (
                      <td
                        key={dates[index]}
                        className={styles.heatCell}
                        style={
                          {
                            '--intensity': `${max ? (value / max) * 60 : 0}%`,
                          } as React.CSSProperties
                        }
                      >
                        {value}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
