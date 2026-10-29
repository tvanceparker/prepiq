import React from 'react';
import { Line } from 'react-chartjs-2';
import 'chart.js/auto';
import { useWasteDashboard } from './hooks/useWasteDashboard';
import { Workspace, WorkspaceHeader, Panel, Stat } from '../../ui/workspace';
import { Button, Field, Notice } from '../../ui/controls';
import { useChartTheme } from '../../ui/useChartTheme';
import ReportChart from '../sales/components/ReportChart';
import { DataTable, type ColumnDef } from '../../ui/DataTable';
import styles from '../sales/Reports.module.css';
const money = (value: number) => `$${Number(value || 0).toFixed(2)}`;
export default function WasteDashboard() {
  const {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    typeFilter,
    setTypeFilter,
    query,
    data,
    filteredTrend,
    topInsights,
    setQuickRange,
  } = useWasteDashboard();
  const theme = useChartTheme();
  const chart = {
    labels: filteredTrend.map(row => row.bucket_start),
    datasets: [
      {
        label: 'Waste cost ($)',
        data: filteredTrend.map(row => row.total_cost),
        borderColor: theme.colors[3],
        backgroundColor: theme.colors[3],
        tension: 0.3,
        fill: false,
      },
    ],
  };
  const columns: ColumnDef<any>[] = [
    { accessorKey: 'label', header: 'Driver' },
    {
      accessorKey: 'total_cost',
      header: 'Cost',
      cell: ({ getValue }) => money(Number(getValue())),
    },
    {
      accessorKey: 'total_quantity',
      header: 'Logged quantity',
      cell: ({ getValue }) => Number(getValue()).toFixed(2),
    },
  ];
  return (
    <Workspace>
      <WorkspaceHeader
        title="Waste Dashboard"
        description="Review recorded waste costs and their operational drivers."
      />
      <Panel title="Report filters">
        <div className={styles.row}>
          {[30, 60, 90].map(days => (
            <Button key={days} size="small" onPress={() => setQuickRange(days)}>
              Last {days}d
            </Button>
          ))}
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
        </div>
        <div className={styles.row}>
          <Button aria-pressed={typeFilter === 'all'} onPress={() => setTypeFilter('all')}>
            All
          </Button>
          {data?.by_type.map(row => (
            <Button
              key={row.key}
              aria-pressed={typeFilter === row.usage_type}
              onPress={() => setTypeFilter(row.usage_type || 'all')}
            >
              {row.label}
            </Button>
          ))}
        </div>
      </Panel>
      {query.isFetching && <Notice live>Loading waste analysis…</Notice>}
      {query.error && (
        <Notice tone="error">
          Unable to load waste analysis. <Button onPress={() => query.refetch()}>Retry</Button>
        </Notice>
      )}
      {data && (
        <>
          <div className={styles.grid}>
            <Stat
              label="Total waste cost"
              value={money(data.total_waste_cost)}
              detail={`Average daily ${money(data.average_daily_cost)}`}
            />
            <Stat
              label="Logged waste quantity"
              value={data.total_waste_quantity.toFixed(2)}
              detail="May include different units; compare costs across ingredients"
            />
            <Stat
              label="Top driver"
              value={data.top_ingredients[0]?.label || 'No waste logged'}
              detail={
                data.top_ingredients[0] ? money(data.top_ingredients[0].total_cost) : undefined
              }
            />
          </div>
          <Panel title="Waste trend" description="Daily totals across all waste types.">
            {typeFilter !== 'all' && (
              <Notice>
                The selected type filters the breakdown below. Daily type-specific values are
                unavailable; this trend shows actual totals for all types.
              </Notice>
            )}
            {!filteredTrend.length ? (
              <p>No waste logged for this range.</p>
            ) : (
              <ReportChart label="All-type daily waste cost" data={filteredTrend}>
                <Line
                  aria-label="Daily recorded waste cost"
                  data={chart}
                  options={{
                    responsive: true,
                    animation: false as const,
                    maintainAspectRatio: false,
                    plugins: { legend: { labels: { color: theme.textColor } } },
                    scales: {
                      x: { ticks: { color: theme.mutedColor }, grid: { color: theme.gridColor } },
                      y: {
                        beginAtZero: true,
                        ticks: { color: theme.mutedColor },
                        grid: { color: theme.gridColor },
                      },
                    },
                  }}
                />
              </ReportChart>
            )}
          </Panel>
          <div className={styles.grid}>
            <Panel title="By type">
              <DataTable
                label="Waste by type"
                data={data.by_type.filter(
                  row => typeFilter === 'all' || row.usage_type === typeFilter
                )}
                columns={columns}
              />
            </Panel>
            <Panel title="Top ingredients">
              <DataTable label="Waste ingredients" data={data.top_ingredients} columns={columns} />
            </Panel>
            <Panel title="Top reasons">
              <DataTable label="Waste reasons" data={data.top_reasons} columns={columns} />
            </Panel>
            <Panel title="Insights & optimization">
              {!topInsights.length ? (
                <p>No insights yet.</p>
              ) : (
                topInsights.map((insight, index) => (
                  <Notice
                    key={index}
                    tone={
                      insight.severity === 'critical'
                        ? 'error'
                        : insight.severity === 'warning'
                          ? 'warning'
                          : 'info'
                    }
                  >
                    <strong>{insight.title}</strong>
                    <p>{insight.detail}</p>
                    {insight.action && <p>{insight.action}</p>}
                  </Notice>
                ))
              )}
            </Panel>
          </div>
        </>
      )}
    </Workspace>
  );
}
