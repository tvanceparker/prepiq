import { useQuery } from '@tanstack/react-query';
import { getDailyOverview, getProDailyOverview } from '../../../api/dashboard';

export function useDailyOverview(full = false) {
  const query = useQuery({
    queryKey: ['dashboard', 'daily-overview', full ? 'full' : 'basic'],
    queryFn: () => (full ? getProDailyOverview() : getDailyOverview()),
  });
  return {
    data: query.data ?? null,
    loading: query.isLoading,
    error: query.error,
    refresh: query.refetch,
    refreshing: query.isFetching,
  };
}
