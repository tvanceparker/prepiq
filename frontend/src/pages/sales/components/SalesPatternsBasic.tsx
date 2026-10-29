import reportStyles from '../Reports.module.css';
import { Button, Notice } from '../../../ui/controls';
import React, { useState } from 'react';
import { useSalesPatterns } from '../hooks/useSalesPatterns';
import SalesPatternsOverTimeChart from '../charts/SalesPatternsOverTimeChart';
import SalesHeatmap from '../charts/SalesPatternsVisualizer';
import WeekdayAvgChart from '../charts/WeekdayAvgChart';
import SalesChannelBreakdownChart from '../charts/SalesChannelBreakdownChart';
import { PageHeader } from '../../../components/PageHeader';
import DateSelector from '../../../components/DateSelector';
import { ChartNoAxesCombined as InsightsOutlinedIcon } from 'lucide-react';
export default function SalesPatternsBasic() {
  const {
    startDate,
    setStartDate,
    endDate,
    setEndDate,
    byRevenue,
    setByRevenue,
    normalize,
    setNormalize,
    salesOverTime,
    heatmapData,
    weekdayAvg,
    channelBreakdown,
    loading,
    error,
  } = useSalesPatterns();

  // State for layout mode: "grid" (2 columns) or "single" (1 column)
  const [layoutMode, setLayoutMode] = useState('grid');

  // Prepare charts config to map easily
  const charts = [
    {
      title: 'Sales Over Time by Item',
      component: <SalesPatternsOverTimeChart data={salesOverTime} />,
    },
    {
      title: 'Sales Heatmap',
      component: <SalesHeatmap data={heatmapData} />,
    },
    {
      title: 'Average Sales by Weekday',
      component: <WeekdayAvgChart data={weekdayAvg} />,
    },
    {
      title: 'Sales Channel Breakdown',
      component: <SalesChannelBreakdownChart data={channelBreakdown} />,
    },
  ];
  return (
    <section className={reportStyles.page}>
      <PageHeader
        eyebrow="Sales and forecasting"
        title="Sales Patterns"
        description="Explore trend direction, weekday behavior, and channel mix with controls that keep comparison mode and normalization visible while you review the charts."
        icon={<InsightsOutlinedIcon />}
      />

      {/* Controls */}
      <div className={reportStyles.stack}>
        <DateSelector
          label="Select Date Range"
          startDate={new Date(startDate)}
          endDate={new Date(endDate)}
          onStartDateChange={date => setStartDate(date.toISOString().slice(0, 10))}
          onEndDateChange={date => setEndDate(date.toISOString().slice(0, 10))}
          mode="range"
          direction="backward"
        />

        <Button aria-pressed={byRevenue} onPress={() => setByRevenue(!byRevenue)}>
          {byRevenue ? 'Viewing: Revenue' : 'Viewing: Count'}
        </Button>

        <Button aria-pressed={normalize} onPress={() => setNormalize(!normalize)}>
          {normalize ? 'Normalize Off' : 'Normalize On'}
        </Button>
      </div>

      {/* Layout toggle buttons */}
      <div className={reportStyles.stack}>
        <div role="group" aria-label="Chart layout" className={reportStyles.row}>
          <Button
            onPress={() => setLayoutMode('grid')}
            aria-pressed={layoutMode === 'grid'}
            variant={layoutMode === 'grid' ? 'primary' : 'secondary'}
          >
            Grid View
          </Button>
          <Button
            onPress={() => setLayoutMode('single')}
            aria-pressed={layoutMode === 'single'}
            variant={layoutMode === 'single' ? 'primary' : 'secondary'}
          >
            Single Column View
          </Button>
        </div>
      </div>

      {/* Loading */}
      {loading && (
        <div className={reportStyles.stack}>
          <p role="status" className={reportStyles.muted}>
            Loading…
          </p>
          <p className={reportStyles.muted}>Loading data...</p>
        </div>
      )}

      {/* Error */}
      {error && <Notice tone={'error'}>Error loading data: {error.message}</Notice>}

      {/* Content */}
      {!loading && !error && (
        <div
          role="group"
          aria-label="Sales charts"
          className={layoutMode === 'grid' ? reportStyles.grid : reportStyles.stack}
        >
          {charts.map(({ title, component }) => (
            <section key={title} className={reportStyles.panel} aria-label={title}>
              <h2>{title}</h2>
              {component}
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
