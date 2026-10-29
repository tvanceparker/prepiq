import React from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from 'recharts';
import { useIngredientCostTrends } from './hooks/useIngredientCostTrends';
import { Workspace, WorkspaceHeader, Panel, Stat } from '../../ui/workspace';
import { Button, Field, MultiSelectField, SelectField, Notice, Badge } from '../../ui/controls';
import ReportChart from '../sales/components/ReportChart';
import styles from '../sales/Reports.module.css';
const money = (value: number) =>
  `$${Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
export default function IngredientTrends() {
  const {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    granularity,
    setGranularity,
    ingredientIds,
    setIngredientIds,
    supplierIds,
    setSupplierIds,
    query,
    chartData,
    labeledSeries,
    availableIngredients,
    availableSuppliers,
    topMovers,
    setQuickRangeDays,
  } = useIngredientCostTrends();
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Profit & waste analytics"
        title="Ingredient Cost Trends"
        description="Track delivered ingredient spend by date, supplier and ingredient."
      />
      <Panel title="Report filters">
        <div className={styles.row}>
          <Field
            label="Start date"
            type="date"
            value={startDate}
            onChange={event => setStartDate(event.target.value)}
          />
          <Field
            label="End date"
            type="date"
            value={endDate}
            onChange={event => setEndDate(event.target.value)}
          />
          {[30, 60, 90].map(days => (
            <Button key={days} size="small" onPress={() => setQuickRangeDays(days)}>
              Last {days}d
            </Button>
          ))}
          <SelectField
            label="Granularity"
            value={granularity}
            onChange={value => setGranularity(value as typeof granularity)}
            options={[
              { id: 'daily', label: 'Daily' },
              { id: 'weekly', label: 'Weekly' },
            ]}
          />
        </div>
        <div className={styles.grid}>
          <MultiSelectField
            label="Filter ingredients"
            selected={ingredientIds.map(String)}
            onChange={keys => setIngredientIds(keys.map(Number))}
            options={availableIngredients.map(option => ({
              id: String(option.id),
              label: option.name,
            }))}
          />
          <MultiSelectField
            label="Filter suppliers"
            selected={supplierIds.map(String)}
            onChange={keys => setSupplierIds(keys.map(Number))}
            options={availableSuppliers.map(option => ({
              id: String(option.id),
              label: option.name,
            }))}
          />
        </div>
      </Panel>
      {query.isFetching && <Notice live>Loading delivered ingredient costs…</Notice>}
      {query.error && (
        <Notice tone="error">
          Unable to load cost trends. <Button onPress={() => query.refetch()}>Retry</Button>
        </Notice>
      )}
      {query.data && (
        <>
          <div className={styles.grid}>
            <Stat
              label="Total spend"
              value={money(query.data.total_cost)}
              detail="Based on delivered purchase orders"
            />
            <Stat label="Active ingredients" value={query.data.series.length} />
            <Stat
              label="Granularity"
              value={granularity === 'daily' ? 'Daily buckets' : 'Weekly buckets'}
              detail="Delivery date determines the bucket"
            />
          </div>
          <Panel title="Cost over time">
            {!chartData.length ? (
              <p>No delivered purchase order items in the selected range.</p>
            ) : (
              <ReportChart label="Delivered ingredient costs" data={chartData}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="var(--ui-border)" strokeDasharray="3 3" />
                    <XAxis dataKey="bucket_start" stroke="var(--ui-muted)" />
                    <YAxis stroke="var(--ui-muted)" tickFormatter={value => money(Number(value))} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: 'var(--ui-surface)',
                        color: 'var(--ui-text)',
                        borderColor: 'var(--ui-border)',
                      }}
                      formatter={value => money(Number(value))}
                    />
                    <Legend />
                    {labeledSeries.map((series, index) => (
                      <Line
                        isAnimationActive={false}
                        key={series.label}
                        type="monotone"
                        dataKey={series.label}
                        stroke={`var(--ui-chart-${(index % 4) + 1})`}
                        strokeWidth={2}
                        dot={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </ReportChart>
            )}
          </Panel>
          <div className={styles.grid}>
            <Panel
              title="Top movers"
              description="First-to-last delivered spend bucket change; this is not a unit-price comparison."
            >
              {!topMovers.length ? (
                <p>Not enough comparable buckets to calculate movers.</p>
              ) : (
                <ul>
                  {topMovers.map((row, index) => (
                    <li key={`${row.id}-${index}`}>
                      {row.name} {row.supplier && `(${row.supplier})`}{' '}
                      <Badge>
                        {row.changePct >= 0 ? '+' : ''}
                        {row.changePct.toFixed(1)}%
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
            <Panel title="Series snapshot">
              {!labeledSeries.length ? (
                <p>Select filters to populate series.</p>
              ) : (
                <ul>
                  {labeledSeries.map(series => (
                    <li key={series.label}>
                      {series.label}: {money(series.total_cost)} · {series.points.length} buckets
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>
        </>
      )}
    </Workspace>
  );
}
