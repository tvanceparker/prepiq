import { useQuery } from '@tanstack/react-query';
import { useContext } from 'react';
import { getDailyOverview, getFullDailyOverview } from '../../../api/dashboard';
import { AuthContext } from '../../../contexts/AuthContext';
import type { DailyOverviewDTO, FullDailyOverviewDTO } from '../../../interfaces/dashboard';
export function useDailyOverview(refreshKey?: any) {
  const { tier } = useContext(AuthContext);
  const { data, isLoading, error, refetch } = useQuery<
    DailyOverviewDTO | FullDailyOverviewDTO | null,
    Error
  >({
    queryKey: ['dailyOverview', tier, refreshKey],
    queryFn: tier === 'full' ? getFullDailyOverview : getDailyOverview,
  });
  return { data: data ?? null, loading: isLoading, error, refetch };
}
