import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { getWasteAnalytics } from '../../../api/analytics';
import { WasteAnalyticsResponse, WasteInsight } from '../../../interfaces/analytics';

const iso = (d: Date) => d.toISOString().slice(0, 10);
const today = new Date();
const defaultStart = new Date();
defaultStart.setDate(today.getDate() - 30);

export function useWasteDashboard() {
  const [startDate, setStartDate] = useState<string>(iso(defaultStart));
  const [endDate, setEndDate] = useState<string>(iso(today));
  const [typeFilter, setTypeFilter] = useState<string>('all');

  const query = useQuery<WasteAnalyticsResponse>({
    queryKey: ['mobile-waste-analytics', startDate, endDate],
    queryFn: () => getWasteAnalytics({ start_date: startDate, end_date: endDate }),
    enabled: Boolean(startDate && endDate),
  });

  const data = query.data;

  // The server provides all-type daily totals, not daily totals for each usage type.
  const filteredTrend = data?.trend || [];
  const filteredTypes = (data?.by_type || []).filter(
    row => typeFilter === 'all' || row.usage_type === typeFilter
  );

  const insights: WasteInsight[] = data?.insights || [];

  const setQuickRange = (days: number) => {
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - days);
    setStartDate(iso(start));
    setEndDate(iso(end));
  };

  return {
    startDate,
    endDate,
    setStartDate,
    setEndDate,
    typeFilter,
    setTypeFilter,
    query,
    data,
    filteredTrend,
    filteredTypes,
    insights,
    setQuickRange,
  };
}
