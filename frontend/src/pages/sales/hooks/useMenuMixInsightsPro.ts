import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  getSalesBreakdownPro,
  getSalesOverTimePro,
  getTopBottomItemsPro,
} from '../../../api/forecast';
export default function useMenuMixInsightsPro(
  startDate: string,
  endDate: string,
  byRevenue: boolean
) {
  const [topView, setTopView] = useState(true);
  const [count, setCount] = useState('3');
  const [selectedMenuItemIds, setSelectedMenuItemIds] = useState<number[]>([]);
  const query = useQuery({
    queryKey: ['sales', 'menu-mix', 'full', startDate, endDate, byRevenue, topView],
    enabled: Boolean(startDate && endDate),
    queryFn: async () => {
      const [breakdownData, overTimeData, topBottomData] = await Promise.all([
        getSalesBreakdownPro(startDate, endDate, byRevenue),
        getSalesOverTimePro(startDate, endDate, byRevenue),
        getTopBottomItemsPro(startDate, endDate, byRevenue, topView, 10),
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
