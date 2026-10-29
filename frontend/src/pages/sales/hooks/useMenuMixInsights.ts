import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getSalesBreakdown, getSalesOverTime, getTopBottomItems } from '../../../api/forecast';
export default function useMenuMixInsights(startDate: string, endDate: string, byRevenue: boolean) {
  const [topView, setTopView] = useState(true);
  const [count, setCount] = useState('3');
  const [selectedMenuItemIds, setSelectedMenuItemIds] = useState<number[]>([]);
  const query = useQuery({
    queryKey: ['sales', 'menu-mix', 'basic', startDate, endDate, byRevenue, topView],
    enabled: Boolean(startDate && endDate),
    queryFn: async () => {
      const [breakdownData, overTimeData, topBottomData] = await Promise.all([
        getSalesBreakdown(startDate, endDate, byRevenue),
        getSalesOverTime(startDate, endDate, byRevenue),
        getTopBottomItems(startDate, endDate, byRevenue, topView, 10),
      ]);
      return { breakdownData, overTimeData, topBottomData };
    },
  });
  return {
    breakdownData: query.data?.breakdownData || [],
    overTimeData: query.data?.overTimeData || [],
    topBottomData: query.data?.topBottomData || [],
    topView,
    setTopView,
    count,
    setCount,
    selectedMenuItemIds,
    setSelectedMenuItemIds,
    loading: query.isLoading,
    error: query.error,
    retry: query.refetch,
  };
}
