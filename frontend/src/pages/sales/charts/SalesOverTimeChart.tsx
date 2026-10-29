import React from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
  ResponsiveContainer,
} from 'recharts';
import { Panel } from '../../../ui/workspace';
import ReportChart from '../components/ReportChart';
export default function SalesOverTimeChart({ data, byRevenue }) {
  const names = Array.from(
    new Set<string>(data.flatMap(row => Object.keys(row).filter(key => key !== 'date')))
  );
  return (
    <Panel title={`Sales Over Time – ${byRevenue ? 'Revenue $' : 'Quantity'}`}>
      {!data.length ? (
        <p>No sales over time data available.</p>
      ) : (
        <ReportChart label="Sales over time" data={data}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data}>
              <CartesianGrid stroke="var(--ui-border)" />
              <XAxis dataKey="date" stroke="var(--ui-muted)" />
              <YAxis stroke="var(--ui-muted)" />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--ui-surface)',
                  color: 'var(--ui-text)',
                  borderColor: 'var(--ui-border)',
                }}
              />
              <Legend />
              {names.map((name, index) => (
                <Line
                  isAnimationActive={false}
                  key={name}
                  type="monotone"
                  dataKey={name}
                  name={name}
                  stroke={`var(--ui-chart-${(index % 4) + 1})`}
                  dot={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </ReportChart>
      )}
    </Panel>
  );
}
