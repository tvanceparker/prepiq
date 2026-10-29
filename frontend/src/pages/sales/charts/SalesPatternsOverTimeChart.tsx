import React, { useMemo } from 'react';
import { Line } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  LineElement,
  PointElement,
  LinearScale,
  Title,
  Tooltip,
  Legend,
  CategoryScale,
} from 'chart.js';
import { useChartTheme } from '../../../ui/useChartTheme';
import ReportChart from '../components/ReportChart';
ChartJS.register(LineElement, PointElement, LinearScale, Title, Tooltip, Legend, CategoryScale);
export default function SalesPatternsOverTimeChart({ data }) {
  const theme = useChartTheme();
  const names = useMemo(
    () => Array.from(new Set<string>((data || []).map(row => row.menu_item_name))),
    [data]
  );
  const rows = useMemo(() => {
    const grouped: Record<string, any> = {};
    (data || []).forEach(row => {
      const date = row.date || row.sale_timestamp?.slice(0, 10);
      if (!date) return;
      grouped[date] ||= { date };
      grouped[date][row.menu_item_name] = Number(row.value || 0);
    });
    return Object.values(grouped).sort((a, b) => a.date.localeCompare(b.date));
  }, [data]);
  if (!rows.length) return <p>No sales-over-time data to display.</p>;
  const chartData = {
    labels: rows.map(row => row.date),
    datasets: names.map((name, index) => ({
      label: name,
      data: rows.map(row => row[name] ?? 0),
      borderColor: theme.colors[index % theme.colors.length],
      backgroundColor: theme.colors[index % theme.colors.length],
      fill: false,
      tension: 0.3,
      pointRadius: 4,
    })),
  };
  return (
    <ReportChart label="Sales over time by item" data={rows}>
      <Line
        aria-label="Sales patterns over time"
        data={chartData}
        options={{
          responsive: true,
          animation: false,
          maintainAspectRatio: false,
          plugins: {
            legend: { labels: { color: theme.textColor } },
            tooltip: {
              backgroundColor: theme.backgroundColor,
              titleColor: theme.textColor,
              bodyColor: theme.textColor,
              borderColor: theme.gridColor,
              borderWidth: 1,
            },
          },
          scales: {
            x: {
              ticks: { color: theme.mutedColor },
              grid: { color: theme.gridColor },
              title: { display: true, text: 'Date', color: theme.textColor },
            },
            y: {
              beginAtZero: true,
              ticks: { color: theme.mutedColor },
              grid: { color: theme.gridColor },
              title: { display: true, text: 'Sales', color: theme.textColor },
            },
          },
        }}
      />
    </ReportChart>
  );
}
