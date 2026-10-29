import React from 'react';
import { Line, Bar } from 'react-chartjs-2';
import 'chart.js/auto';
import { Workspace, WorkspaceHeader, Panel, Stat } from '../../ui/workspace';
import { Button, Notice } from '../../ui/controls';
import { DataTable, type ColumnDef } from '../../ui/DataTable';
import { useChartTheme } from '../../ui/useChartTheme';
import ReportChart from '../sales/components/ReportChart';
import { useQuickAnalytics } from './hooks/useQuickAnalytics';
import styles from '../sales/Reports.module.css';
export default function QuickAnalytics() {
  const { days, setDays, query } = useQuickAnalytics();
  const theme = useChartTheme();
  const data = query.data;
  const options = {
    responsive: true,
    animation: false as const,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: theme.backgroundColor,
        titleColor: theme.textColor,
        bodyColor: theme.textColor,
      },
    },
    scales: {
      x: { ticks: { color: theme.mutedColor }, grid: { color: theme.gridColor } },
      y: {
        beginAtZero: true,
        ticks: { color: theme.mutedColor },
        grid: { color: theme.gridColor },
      },
    },
  };
  const dataset = (values: number[], label: string, index: number) => [
    {
      label,
      data: values,
      borderColor: theme.colors[index],
      backgroundColor: theme.colors[index],
      tension: 0.3,
    },
  ];
  const change = (value: number) =>
    `${value > 0 ? '+' : ''}${Number(value).toFixed(1)}% vs previous period`;
  const columns: ColumnDef<any>[] = [
    { accessorKey: 'name', header: 'Item' },
    { accessorKey: 'units', header: 'Units' },
    {
      accessorKey: 'revenue',
      header: 'Revenue',
      cell: ({ getValue }) => `$${Number(getValue()).toFixed(2)}`,
    },
    {
      accessorKey: 'change',
      header: 'Trend',
      cell: ({ row }) =>
        row.original.trend === 'neutral' && row.original.change === 0
          ? 'Not available'
          : change(row.original.change),
    },
  ];
  return (
    <Workspace>
      <WorkspaceHeader
        title="Quick Analytics"
        description="Sales-based operating estimates and menu performance."
        actions={
          <>
            {[7, 14, 30].map(range => (
              <Button key={range} aria-pressed={days === range} onPress={() => setDays(range)}>
                {range} Days
              </Button>
            ))}
          </>
        }
      />
      {query.isLoading && <Notice live>Loading analytics…</Notice>}
      {query.error && (
        <Notice tone="error">
          Unable to load analytics. <Button onPress={() => query.refetch()}>Retry</Button>
        </Notice>
      )}
      {data && (
        <>
          <Notice>
            Orders and customers are quantity-based estimates, not distinct transactions or visits.
            Revenue uses current menu prices. Per-item trends are not measured by this report.
            Hourly values reflect recorded sale quantities.
          </Notice>
          <div className={styles.grid}>
            <Stat
              label="Sales at current prices"
              value={`$${data.summary.total_sales.toLocaleString()}`}
              detail={change(data.summary.wow_sales_change)}
            />
            <Stat
              label="Estimated orders"
              value={data.summary.total_orders}
              detail={change(data.summary.wow_orders_change)}
            />
            <Stat
              label="Average value per unit"
              value={`$${data.summary.avg_order_value.toFixed(2)}`}
              detail={change(data.summary.wow_avg_change)}
            />
            <Stat
              label="Estimated customers"
              value={data.summary.total_customers}
              detail={change(data.summary.wow_customers_change)}
            />
          </div>
          <div className={styles.grid}>
            <Panel title="Daily Sales Trend">
              <ReportChart label="Daily sales" data={data.daily_sales}>
                <Line
                  aria-label="Daily sales"
                  options={options}
                  data={{
                    labels: data.daily_sales.map(row => row.date),
                    datasets: dataset(
                      data.daily_sales.map(row => row.sales),
                      'Sales ($)',
                      0
                    ),
                  }}
                />
              </ReportChart>
            </Panel>
            <Panel title="Daily Unit Volume">
              <ReportChart label="Daily quantity-based orders" data={data.daily_sales}>
                <Bar
                  aria-label="Daily quantity-based orders"
                  options={options}
                  data={{
                    labels: data.daily_sales.map(row => row.date),
                    datasets: dataset(
                      data.daily_sales.map(row => row.orders),
                      'Quantity-based orders',
                      1
                    ),
                  }}
                />
              </ReportChart>
            </Panel>
          </div>
          <Panel title="Hourly Unit Pattern">
            {data.hourly_pattern.some(value => value > 0) ? (
              <ReportChart
                label="Hourly unit volume"
                data={data.hourly_pattern.map((value, hour) => ({ hour, units: value }))}
              >
                <Bar
                  aria-label="Hourly unit volume"
                  options={options}
                  data={{
                    labels: data.hourly_pattern.map(
                      (_, hour) => `${String(hour).padStart(2, '0')}:00`
                    ),
                    datasets: dataset(data.hourly_pattern, 'Hourly unit volume', 2),
                  }}
                />
              </ReportChart>
            ) : (
              <Notice>No hourly sales quantities are recorded for this range.</Notice>
            )}
          </Panel>
          <div className={styles.grid}>
            <Panel title="Top Performers">
              <DataTable label="Top performers" data={data.top_items} columns={columns} />
            </Panel>
            <Panel title="Needs Attention">
              <DataTable
                label="Items needing attention"
                data={data.bottom_items}
                columns={columns}
              />
            </Panel>
          </div>
        </>
      )}
    </Workspace>
  );
}
