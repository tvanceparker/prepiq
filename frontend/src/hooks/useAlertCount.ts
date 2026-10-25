import { useQuery } from '@tanstack/react-query';
import { fetchActiveAlertCount } from '../api/alerts';

interface UseAlertCountResult {
  count: number;
  loading: boolean;
}

const DEFAULT_POLL_INTERVAL = 600_000; // 10 minutes

export default function useAlertCount(
  pollInterval: number = DEFAULT_POLL_INTERVAL
): UseAlertCountResult {
  const query = useQuery({
    queryKey: ['activeAlertCount'],
    queryFn: fetchActiveAlertCount,
    refetchInterval: pollInterval > 0 ? pollInterval : false,
  });

  return { count: query.data?.count ?? 0, loading: query.isLoading };
}
