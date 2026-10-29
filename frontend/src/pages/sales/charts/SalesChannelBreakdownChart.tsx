import React from 'react';
import { PieChart, Pie, Cell, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import ReportChart from '../components/ReportChart';
export default function SalesChannelBreakdownChart({ data }) {
  if (!data?.length) return <p>No sales channel data available.</p>;
  return (
    <ReportChart label="Sales channel breakdown" data={data}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            isAnimationActive={false}
            data={data}
            dataKey="value"
            nameKey="sales_channel"
            outerRadius={90}
            label={({ sales_channel }) => sales_channel}
          >
            {data.map((row, index) => (
              <Cell key={index} fill={`var(--ui-chart-${(index % 4) + 1})`} />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--ui-surface)',
              color: 'var(--ui-text)',
              borderColor: 'var(--ui-border)',
            }}
          />
          <Legend />
        </PieChart>
      </ResponsiveContainer>
    </ReportChart>
  );
}
