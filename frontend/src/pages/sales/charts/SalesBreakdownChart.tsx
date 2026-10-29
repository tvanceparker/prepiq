import React, { useMemo, useState } from 'react';
import { PieChart, Pie, Cell, Tooltip, Treemap, ResponsiveContainer } from 'recharts';
import { Button, SelectField } from '../../../ui/controls';
import { Panel } from '../../../ui/workspace';
import ReportChart from '../components/ReportChart';
import styles from '../Reports.module.css';
export default function SalesBreakdownChart({ data, byRevenue }) {
  const [breakdownType, setBreakdownType] = useState('menu_item_name');
  const [chartType, setChartType] = useState('pie');
  const transformed = useMemo(() => {
    const grouped: Record<string, number> = {};
    (data || []).forEach(row => {
      const key = row[breakdownType];
      if (key) grouped[key] = (grouped[key] || 0) + Number(row.metric);
    });
    const total = Object.values(grouped).reduce((sum, value) => sum + value, 0);
    return Object.entries(grouped).map(([name, metric]) => ({
      name,
      metric,
      percent_of_total: total ? (metric / total) * 100 : 0,
    }));
  }, [data, breakdownType]);
  return (
    <Panel title={`Sales Breakdown – ${byRevenue ? 'Revenue $' : 'Quantity'}`}>
      <div className={styles.row}>
        <SelectField
          label="Breakdown by"
          value={breakdownType}
          onChange={setBreakdownType}
          options={[
            { id: 'menu_item_name', label: 'Menu Item' },
            { id: 'category', label: 'Category' },
            { id: 'sales_channel', label: 'Sales Channel' },
          ]}
        />
        <Button onPress={() => setChartType(chartType === 'pie' ? 'treemap' : 'pie')}>
          {chartType === 'pie' ? 'Treemap' : 'Pie'}
        </Button>
      </div>
      {!transformed.length ? (
        <p>No breakdown data available.</p>
      ) : (
        <ReportChart label="Sales breakdown" data={transformed}>
          <ResponsiveContainer width="100%" height="100%">
            {chartType === 'pie' ? (
              <PieChart>
                <Pie
                  isAnimationActive={false}
                  data={transformed}
                  dataKey="percent_of_total"
                  nameKey="name"
                  outerRadius={95}
                  label={({ name, percent }) => `${name} (${(percent * 100).toFixed(1)}%)`}
                >
                  {transformed.map((_, index) => (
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
              </PieChart>
            ) : (
              <Treemap
                isAnimationActive={false}
                data={transformed}
                dataKey="metric"
                nameKey="name"
                stroke="var(--ui-border)"
                fill="var(--ui-chart-1)"
              />
            )}
          </ResponsiveContainer>
        </ReportChart>
      )}
    </Panel>
  );
}
