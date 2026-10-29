import reportStyles from '../Reports.module.css';
import { Notice, Button, Badge } from '../../../ui/controls';
/**
 * Pro Tier Menu Mix Insights
 * Extends Basic tier with cost analysis and profitability metrics
 */

import React, { useMemo, useState, useEffect } from 'react';
import DateSelector from '../../../components/DateSelector';
import SalesBreakdownChart from '../charts/SalesBreakdownChart';
import SalesOverTimeChart from '../charts/SalesOverTimeChart';
import TopBottomItemsChart from '../charts/TopBottomItemsChart';
import useMenuMixInsightsPro from '../hooks/useMenuMixInsightsPro';
import { getSalesDateRange } from '../../../api/forecast';
import FilterButtons from '../../../components/FilterButtons';
import { PageHeader } from '../../../components/PageHeader';
function getDateNDaysAgo(n: number): Date {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d;
}
export default function MenuMixInsightsPro() {
  const defaultEndDate = getDateNDaysAgo(0);
  const defaultStartDate = getDateNDaysAgo(7);
  const [startDate, setStartDate] = useState<Date>(defaultStartDate);
  const [endDate, setEndDate] = useState<Date>(defaultEndDate);
  const [byRevenue, setByRevenue] = useState(true);
  useEffect(() => {
    let isActive = true;
    const normalizeDate = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const clampStartDate = (start: Date, min?: Date) => {
      if (!min) return start;
      return start < min ? min : start;
    };
    const refreshRange = async () => {
      try {
        const range = await getSalesDateRange();
        if (!isActive || !range?.max_date) return;
        const minDate = range.min_date ? normalizeDate(new Date(range.min_date)) : undefined;
        const maxDate = normalizeDate(new Date(range.max_date));
        const currentStart = normalizeDate(startDate);
        const currentEnd = normalizeDate(endDate);
        const outOfRange = (minDate && currentEnd < minDate) || currentStart > maxDate;
        if (outOfRange) {
          const newEnd = maxDate;
          const newStartCandidate = new Date(maxDate);
          newStartCandidate.setDate(newStartCandidate.getDate() - 7);
          const newStart = clampStartDate(newStartCandidate, minDate);
          if (isActive) {
            setStartDate(newStart);
            setEndDate(newEnd);
          }
        }
      } catch (err) {
        console.error('Failed to load sales date range:', err);
      }
    };
    refreshRange();
    return () => {
      isActive = false;
    };
  }, [startDate, endDate]);
  const startDateStr =
    startDate instanceof Date ? startDate.toISOString().slice(0, 10) : String(startDate);
  const endDateStr = endDate instanceof Date ? endDate.toISOString().slice(0, 10) : String(endDate);
  const {
    breakdownData,
    overTimeData,
    topBottomData,
    topView,
    setTopView,
    count,
    setCount,
    selectedMenuItemIds,
    setSelectedMenuItemIds,
    loading,
    error,
    retry,
  } = useMenuMixInsightsPro(startDateStr, endDateStr, byRevenue);

  // Extract unique menu items from breakdown data
  const allMenuItems = useMemo(() => {
    return Array.from(
      new Map(
        breakdownData
          .filter(item => item.menu_item_name)
          .map(item => [item.menu_item_id, item.menu_item_name])
      )
    ).map(([id, name]) => ({
      id: id as number,
      name: String(name || ''),
    }));
  }, [breakdownData]);
  useEffect(() => {
    if (allMenuItems.length > 0 && selectedMenuItemIds.length === 0) {
      setSelectedMenuItemIds(allMenuItems.map(item => item.id));
    }
  }, [allMenuItems, selectedMenuItemIds, setSelectedMenuItemIds]);

  // Filter data based on selected items
  const filteredBreakdownData =
    selectedMenuItemIds.length === 0
      ? breakdownData
      : breakdownData.filter(item => selectedMenuItemIds.includes(item.menu_item_id));
  const filteredOverTimeData =
    selectedMenuItemIds.length === 0
      ? overTimeData
      : overTimeData.filter(item => selectedMenuItemIds.includes(item.menu_item_id));
  const chartDataByDate = useMemo(() => {
    if (!filteredOverTimeData || filteredOverTimeData.length === 0) return [];
    const grouped: Record<string, any> = {};
    for (const item of filteredOverTimeData) {
      const date = item.sale_date;
      const itemName = item.menu_item_name || `Item ${item.menu_item_id}`;
      if (!grouped[date])
        grouped[date] = {
          date,
        };
      // Create individual column for each menu item
      grouped[date][itemName] = byRevenue ? item.revenue : item.quantity;
    }
    return Object.values(grouped).sort((a, b) => a.date.localeCompare(b.date));
  }, [filteredOverTimeData, byRevenue]);
  const filteredTopBottomData =
    selectedMenuItemIds.length === 0
      ? topBottomData
      : topBottomData.filter(item => selectedMenuItemIds.includes(item.menu_item_id));

  // Format currency
  const formatCurrency = (value: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
    }).format(value);

  // Format percentage
  const formatPercent = (value: number) => `${value.toFixed(1)}%`;

  return (
    <section className={reportStyles.page}>
      <PageHeader title="Menu Mix Insights - Full Tier" />

      <div className={reportStyles.stack}>
        <DateSelector
          label="Select Date Range"
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          mode="range"
          direction="backward"
        />
      </div>

      <div className={reportStyles.stack}>
        <Button
          variant={'secondary'}
          aria-pressed={byRevenue}
          onPress={() => setByRevenue(!byRevenue)}
        >
          {byRevenue ? ['Revenue $', 'Quantity'][0] : ['Revenue $', 'Quantity'][1]}
        </Button>
      </div>

      <div className={reportStyles.stack}>
        <FilterButtons
          items={allMenuItems}
          selectedItems={selectedMenuItemIds}
          setSelectedItems={setSelectedMenuItemIds}
          label="Filter by Menu Items"
          allLabel="All Menu Items"
        />
      </div>

      {error && (
        <Notice tone="error">
          Unable to load menu mix. <Button onPress={() => retry()}>Retry</Button>
        </Notice>
      )}
      {loading ? (
        <div className={reportStyles.stack}>
          <p role="status" className={reportStyles.muted}>
            Loading…
          </p>
          <p className={reportStyles.muted}>Loading profitability analysis...</p>
        </div>
      ) : (
        <div className={reportStyles.stack}>
          {/* Profitability Table */}
          <div className={reportStyles.stack}>
            <h2 className={reportStyles.text}>Item Profitability Analysis</h2>
            <div
              className={reportStyles.tableScroll}
              tabIndex={0}
              role="region"
              aria-label="Report table"
            >
              <table className={reportStyles.table}>
                <thead>
                  <tr>
                    <th scope="col">
                      <strong>Item</strong>
                    </th>
                    <th scope="col">
                      <strong>Channel</strong>
                    </th>
                    <th scope="col">
                      <strong>Qty</strong>
                    </th>
                    <th scope="col">
                      <strong>Revenue</strong>
                    </th>
                    <th scope="col">
                      <strong>Recipe Cost</strong>
                    </th>
                    <th scope="col">
                      <strong>Total Cost</strong>
                    </th>
                    <th scope="col">
                      <strong>Profit</strong>
                    </th>
                    <th scope="col">
                      <strong>Margin %</strong>
                    </th>
                    <th scope="col">
                      <strong>Food Cost %</strong>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredBreakdownData.map((item, idx) => (
                    <tr key={idx}>
                      <td>{item.menu_item_name || 'Unknown'}</td>
                      <td>{item.sales_channel ? <Badge>{item.sales_channel}</Badge> : '—'}</td>
                      <td>{item.quantity_sold}</td>
                      <td>{formatCurrency(item.revenue)}</td>
                      <td>{formatCurrency(item.recipe_cost)}</td>
                      <td>{formatCurrency(item.total_cost)}</td>
                      <td>{formatCurrency(item.contribution_margin)}</td>
                      <td>
                        <Badge>{formatPercent(item.gross_margin_pct)}</Badge>
                      </td>
                      <td>{formatPercent(item.food_cost_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <hr className={reportStyles.divider} />

          {/* Existing Charts */}
          <SalesBreakdownChart data={filteredBreakdownData} byRevenue={byRevenue} />
          <SalesOverTimeChart data={chartDataByDate} byRevenue={byRevenue} />
          <TopBottomItemsChart
            data={filteredTopBottomData}
            byRevenue={byRevenue}
            top={topView}
            setTop={setTopView}
            count={count}
            setCount={setCount}
          />
        </div>
      )}
    </section>
  );
}
