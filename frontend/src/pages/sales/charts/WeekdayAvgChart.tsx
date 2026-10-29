import React from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import ReportChart from '../components/ReportChart';
const names = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
export default function WeekdayAvgChart({ data }) {
  if (!data?.length) return <p>No weekday average data available.</p>;
  const rows = data
    .map(row => ({ ...row, name: names[row.weekday] || 'Unknown' }))
    .sort((a, b) => a.weekday - b.weekday);
  return (
    <ReportChart label="Average sales by weekday" data={rows}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows}>
          <CartesianGrid stroke="var(--ui-border)" strokeDasharray="3 3" />
          <XAxis dataKey="name" stroke="var(--ui-muted)" />
          <YAxis stroke="var(--ui-muted)" allowDecimals={false} />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--ui-surface)',
              color: 'var(--ui-text)',
              borderColor: 'var(--ui-border)',
            }}
          />
          <Bar isAnimationActive={false} dataKey="average_value" fill="var(--ui-chart-1)" />
        </BarChart>
      </ResponsiveContainer>
    </ReportChart>
  );
}
