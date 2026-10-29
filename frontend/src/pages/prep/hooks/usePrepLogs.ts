import { useQuery } from '@tanstack/react-query';
import { getPrepLogs, type PrepLogParams } from '../../../api/prep';
import type { PrepLog } from '../../../interfaces/prep';
import { useBatchRecipes } from './useBatchRecipes';
export function usePrepLogs(params: PrepLogParams) {
  const logs = useQuery<PrepLog[]>({
    queryKey: ['prep', 'logs', params],
    queryFn: () => getPrepLogs(params),
  });
  const batches = useBatchRecipes();
  return { logs, batches, retry: () => Promise.all([logs.refetch(), batches.refetch()]) };
}
