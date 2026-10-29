import reportStyles from '../Reports.module.css';
import { Badge, Notice } from '../../../ui/controls';
import React, { useState, useEffect, useMemo } from 'react';
import { useForecastAccuracy } from '../hooks/useForecastAccuracy';
import AccuracyChart from './AccuracyChart';
import AccuracyTable from './AccuracyTable';
import FilterButtons from '../../../components/FilterButtons'; // Keep your existing component
import DateSelector from '../../../components/DateSelector';
import { PageHeader } from '../../../components/PageHeader';
import { Target as TrackChangesOutlinedIcon } from 'lucide-react';
const formatDate = date => date.toISOString().split('T')[0];
const getDateNDaysAgo = n => {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d;
};
const getForecastSourceLabel = forecastState =>
  forecastState?.forecast_source_type === 'eod' ? 'EOD' : 'On-demand';
const getForecastAuthorityLabel = forecastState => {
  if (forecastState?.forecast_authority === 'finalized_eod') return 'Finalized EOD';
  if (forecastState?.forecast_authority === 'on_demand_preview') return 'On-demand Preview';
  return 'Unavailable';
};
const formatForecastTimestamp = value => {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleString();
};
const formatForecastRunDate = value => {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString();
};
const formatConfidence = value => {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  return `${Math.round(value * 100)}% confidence`;
};
const ForecastAccuracyBasic = () => {
  const [startDate, setStartDate] = useState(formatDate(getDateNDaysAgo(7)));
  const [endDate, setEndDate] = useState(formatDate(new Date()));
  const {
    filteredChartData,
    filteredTableData,
    chartData,
    tableData,
    computedData,
    forecastState,
    selectedMenuItemIds,
    setSelectedMenuItemIds,
    loading,
    error,
  } = useForecastAccuracy(startDate, endDate);
  const allMenuItems = useMemo(() => {
    const combined = [...chartData, ...tableData, ...computedData];
    return Array.from(
      new Map(combined.map(({ menu_item_id, menu_item_name }) => [menu_item_id, menu_item_name]))
    );
  }, [chartData, tableData, computedData]);
  useEffect(() => {
    if (!selectedMenuItemIds.length && allMenuItems.length) {
      setSelectedMenuItemIds(allMenuItems.map(([id]) => id)); // Select all by default
    }
  }, [allMenuItems, selectedMenuItemIds, setSelectedMenuItemIds]);
  return (
    <section className={reportStyles.page}>
      <PageHeader
        eyebrow="Sales and forecasting"
        title="Forecast Accuracy"
        description="Compare predicted demand against actuals, filter by menu item, and keep the forecast trust state visible while reviewing model performance."
        icon={<TrackChangesOutlinedIcon />}
      />

      {forecastState && (
        <Notice
          tone={
            forecastState.forecast_status === 'ready'
              ? 'info'
              : forecastState.forecast_status === 'failed'
                ? 'error'
                : 'warning'
          }
        >
          <p className={reportStyles.text}>{forecastState.forecast_status_message}</p>
          <div className={reportStyles.row}>
            <Badge>{getForecastAuthorityLabel(forecastState)}</Badge>
            <Badge>{`Usage ${forecastState.forecast_usage_action.toUpperCase()}`}</Badge>
          </div>
          <p className={reportStyles.text}>{forecastState.forecast_usage_message}</p>
          {forecastState.forecast_run_date && (
            <p className={reportStyles.text}>
              Forecast cycle date {formatForecastRunDate(forecastState.forecast_run_date)}
            </p>
          )}
          {forecastState.forecast_generated_at && (
            <p className={reportStyles.text}>
              {forecastState.forecast_reused ? 'Reused' : 'Generated'}{' '}
              {getForecastSourceLabel(forecastState)} forecast finalized on{' '}
              {formatForecastTimestamp(forecastState.forecast_generated_at)}
            </p>
          )}
          {(forecastState.forecast_version ||
            forecastState.forecast_confidence_score !== undefined) && (
            <p className={reportStyles.text}>
              {forecastState.forecast_version
                ? `Version ${forecastState.forecast_version}`
                : 'Version n/a'}
              {formatConfidence(forecastState.forecast_confidence_score)
                ? ` · ${formatConfidence(forecastState.forecast_confidence_score)}`
                : ''}
            </p>
          )}
          {
            <Badge>{`${getForecastSourceLabel(forecastState)} · ${forecastState.forecast_status}`}</Badge>
          }
        </Notice>
      )}

      {/* Date Selector */}
      <div className={reportStyles.stack}>
        <DateSelector
          label="Select Date Range"
          startDate={new Date(startDate)}
          endDate={new Date(endDate)}
          onStartDateChange={date => setStartDate(formatDate(date))}
          onEndDateChange={date => setEndDate(formatDate(date))}
          mode="range"
          direction="backward"
        />
      </div>

      {/* Filter Buttons */}
      <div className={reportStyles.stack}>
        <FilterButtons
          items={allMenuItems.map(([id, name]) => ({
            id,
            name,
          }))}
          selectedItems={selectedMenuItemIds}
          setSelectedItems={setSelectedMenuItemIds}
          label="Filter by Menu Items"
          allLabel="All Menu Items"
        />
      </div>

      {/* Loading & Error */}
      {loading && (
        <div className={reportStyles.stack}>
          <p role="status" className={reportStyles.muted}>
            Loading…
          </p>
        </div>
      )}
      {error && (
        <div className={reportStyles.stack}>
          <Notice tone={'error'}>{error}</Notice>
        </div>
      )}

      {/* Sections */}
      <div className={reportStyles.stack}>
        <AccuracyChart data={filteredChartData} />
      </div>

      <div className={reportStyles.stack}>
        <AccuracyTable data={filteredTableData} />
      </div>
    </section>
  );
};
export default ForecastAccuracyBasic;
