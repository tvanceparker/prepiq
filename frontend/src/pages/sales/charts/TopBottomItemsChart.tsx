import React from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { Button, Field } from '../../../ui/controls';
import { Panel } from '../../../ui/workspace';
import ReportChart from '../components/ReportChart';
import styles from '../Reports.module.css';
export default function TopBottomItemsChart({ data, byRevenue, top, setTop, count, setCount }) {
  const limit = Math.min(10, Math.max(1, Math.trunc(Number(count) || 3)));
  const displayed = data.slice(0, limit);
  return (
    <Panel title={`${top ? 'Top' : 'Bottom'} ${limit} Items`}>
      <div className={styles.row}>
        <Field
          label="Item count"
          type="number"
          min={1}
          max={10}
          value={count}
          onChange={event => setCount(event.target.value)}
          onBlur={() => setCount(String(limit))}
        />
        <Button aria-pressed={top} onPress={() => setTop(true)}>
          Top
        </Button>
        <Button aria-pressed={!top} onPress={() => setTop(false)}>
          Bottom
        </Button>
      </div>
      {!displayed.length ? (
        <p>No top/bottom items found.</p>
      ) : (
        <ReportChart label={`${top ? 'Top' : 'Bottom'} items`} data={displayed}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={displayed}>
              <XAxis dataKey="menu_item_name" stroke="var(--ui-muted)" />
              <YAxis stroke="var(--ui-muted)" />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--ui-surface)',
                  color: 'var(--ui-text)',
                  borderColor: 'var(--ui-border)',
                }}
              />
              <Bar
                isAnimationActive={false}
                dataKey="metric"
                name={byRevenue ? 'Revenue' : 'Quantity'}
                fill="var(--ui-chart-1)"
              />
            </BarChart>
          </ResponsiveContainer>
        </ReportChart>
      )}
    </Panel>
  );
}
