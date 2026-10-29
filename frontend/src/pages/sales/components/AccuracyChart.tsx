import React from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
} from 'recharts';
import ReportChart from './ReportChart';
export default function AccuracyChart({ data }) {
  if (!data.length) return <p>No daily accuracy data to display.</p>;
  const names = Array.from(new Set<string>(data.map(row => row.menu_item_name)));
  const grouped: Record<string, any> = {};
  data.forEach(row => {
    grouped[row.date] ||= { date: row.date };
    grouped[row.date][row.menu_item_name] =
      row.error_percentage == null ? null : Math.max(0, 100 - Number(row.error_percentage));
  });
  const rows = Object.values(grouped).sort((a, b) => a.date.localeCompare(b.date));
  return (
    <>
      <h2>Daily Accuracy Chart (Accuracy %)</h2>
      <ReportChart label="Daily forecast accuracy" data={rows}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            <CartesianGrid stroke="var(--ui-border)" strokeDasharray="3 3" />
            <XAxis dataKey="date" stroke="var(--ui-muted)" />
            <YAxis
              domain={[0, 100]}
              stroke="var(--ui-muted)"
              tickFormatter={value => `${value}%`}
            />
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
                stroke={`var(--ui-chart-${(index % 4) + 1})`}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </ReportChart>
    </>
  );
}
