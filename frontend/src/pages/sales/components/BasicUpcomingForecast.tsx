import React, { useMemo } from 'react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import DateSelector from '../../../components/DateSelector';
import { useUpcomingForecast } from '../hooks/useUpcomingForecast';
import { Workspace, WorkspaceHeader, Panel } from '../../../ui/workspace';
import { Button, Notice } from '../../../ui/controls';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import ForecastTrust from './ForecastTrust';
import styles from '../Reports.module.css';
const displayDate = (value: string) =>
  value ? new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString() : '';
export default function BasicUpcomingForecast() {
  const today = new Date();
  const end = new Date(today);
  end.setDate(end.getDate() + 2);
  const {
    startDate,
    setStartDate,
    endDate,
    setEndDate,
    mode,
    setMode,
    forecastTable,
    forecastTotals,
    topItems,
    forecastState,
    loading,
    error,
  } = useUpcomingForecast(today, end);
  const dayRange = Math.max(
    1,
    Math.round((endDate.getTime() - startDate.getTime()) / 86400000) + 1
  );
  const totals = forecastTotals as any;
  const items = useMemo(() => {
    const quantities = new Map<string, number>();
    forecastTable.forEach(row =>
      quantities.set(
        row.menu_item_name,
        (quantities.get(row.menu_item_name) || 0) + Number(row.forecasted_quantity)
      )
    );
    return Array.from(quantities, ([name, quantity]) => ({
      name,
      quantity,
    }));
  }, [forecastTable]);
  const columns: ColumnDef<any>[] = [
    {
      accessorKey: 'date',
      header: 'Date',
      cell: ({ getValue }) => displayDate(String(getValue())),
    },
    {
      accessorKey: 'menu_item_name',
      header: 'Menu Item',
    },
    {
      accessorKey: 'forecasted_quantity',
      header: 'Forecasted Quantity',
      aggregationFn: 'sum',
    },
  ];
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Sales and forecasting"
        title={`Forecast for Next ${dayRange} Day${dayRange > 1 ? 's' : ''}`}
        description="Review near-term demand and the forecast's authority before planning."
      />
      <ForecastTrust state={forecastState} />
      <Panel>
        <div className={styles.row}>
          <DateSelector
            label="Forecast Date Range"
            startDate={startDate}
            endDate={endDate}
            onStartDateChange={setStartDate}
            onEndDateChange={setEndDate}
            mode="range"
          />
          <Button aria-pressed={mode === 'per_day'} onPress={() => setMode('per_day')}>
            Per Day
          </Button>
          <Button aria-pressed={mode === 'total'} onPress={() => setMode('total')}>
            Full Range
          </Button>
        </div>
      </Panel>
      {loading && <Notice live>Calculating forecast…</Notice>}
      {error && <Notice tone="error">Error loading forecast: {error.message}</Notice>}
      {!loading && !error && (
        <>
          <div className={styles.grid}>
            <Panel
              title="Forecast Totals"
              description={`${startDate.toLocaleDateString()} to ${endDate.toLocaleDateString()}`}
            >
              {mode === 'per_day' ? (
                !Array.isArray(totals) || !totals.length ? (
                  <p>No forecast totals available.</p>
                ) : (
                  totals.map(row => (
                    <div className={styles.stack} key={row.date}>
                      <strong>
                        {displayDate(row.date)}: {row.forecasted_quantity} items — $
                        {Number(row.forecasted_revenue || 0).toFixed(2)}
                      </strong>
                      <ul>
                        {forecastTable
                          .filter(item => item.date === row.date)
                          .map((item, index) => (
                            <li key={`${item.menu_item_name}-${index}`}>
                              {item.menu_item_name}: {item.forecasted_quantity}
                            </li>
                          ))}
                      </ul>
                    </div>
                  ))
                )
              ) : (
                <>
                  <strong>Total Items: {totals?.forecasted_quantity ?? 0}</strong>
                  <strong>
                    Total Revenue: ${Number(totals?.forecasted_revenue ?? 0).toFixed(2)}
                  </strong>
                  <ul>
                    {items.map(item => (
                      <li key={item.name}>
                        {item.name}: {item.quantity}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Panel>
            <Panel title="Top Forecasted Items">
              {!topItems.length ? (
                <p>No top items data available.</p>
              ) : (
                <>
                  <div
                    className={styles.chart}
                    role="img"
                    aria-label="Top forecasted item quantities"
                  >
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={topItems}>
                        <XAxis dataKey="name" stroke="var(--ui-muted)" />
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
                          dataKey="forecasted_quantity"
                          fill="var(--ui-chart-1)"
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <details className={styles.disclosure}>
                    <summary>View forecast chart values</summary>
                    <ul>
                      {topItems.map((row, index) => (
                        <li key={index}>
                          {row.name}: {row.forecasted_quantity}
                        </li>
                      ))}
                    </ul>
                  </details>
                </>
              )}
            </Panel>
          </div>
          <Panel title="Forecast Breakdown">
            <DataTable
              label="Forecast breakdown"
              data={forecastTable}
              columns={columns}
              groupOptions={[
                {
                  id: 'date',
                  label: 'Date',
                },
                {
                  id: 'menu_item_name',
                  label: 'Menu item',
                },
              ]}
              initialGrouping={['date']}
              emptyMessage="No forecast data for selected dates."
            />
          </Panel>
        </>
      )}
    </Workspace>
  );
}
