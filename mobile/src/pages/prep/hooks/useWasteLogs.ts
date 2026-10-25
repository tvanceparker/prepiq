import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { createWasteLog, getIngredients, getWasteLogs } from '../../../api/prep';
import type { WasteLog, WasteLogCreate, WasteLogParams } from '../../../interfaces/prep';

export function useWasteLogs(params: WasteLogParams = {}) {
  const queryClient = useQueryClient();

  const logsQuery = useQuery({
    queryKey: ['prep', 'wasteLogs', params],
    queryFn: () => getWasteLogs(params),
  });

  const createMutation = useMutation({
    mutationFn: (data: WasteLogCreate) => createWasteLog(data),
    onSuccess: () => {
      return queryClient.invalidateQueries({ queryKey: ['prep', 'wasteLogs'] });
    },
  });

  // Group by waste type
  const logsByType = (logsQuery.data ?? []).reduce(
    (acc, log) => {
      if (!acc[log.waste_type]) acc[log.waste_type] = [];
      acc[log.waste_type].push(log);
      return acc;
    },
    {} as Record<string, WasteLog[]>
  );

  // Group by date
  const logsByDate = (logsQuery.data ?? []).reduce(
    (acc, log) => {
      const date = log.created_at.split('T')[0];
      if (!acc[date]) acc[date] = [];
      acc[date].push(log);
      return acc;
    },
    {} as Record<string, WasteLog[]>
  );

  // Calculate total waste by type
  const totalsByType = Object.entries(logsByType).reduce(
    (acc, [type, logs]) => {
      acc[type] = logs.reduce((sum, log) => sum + log.quantity_wasted, 0);
      return acc;
    },
    {} as Record<string, number>
  );

  const refresh = () => {
    return queryClient.invalidateQueries({ queryKey: ['prep', 'wasteLogs'] });
  };

  return {
    logs: logsQuery.data ?? [],
    logsByType,
    logsByDate,
    totalsByType,
    loading: logsQuery.isLoading,
    error: logsQuery.error,

    createWasteLog: createMutation.mutateAsync,
    creating: createMutation.isPending,

    refresh,
  };
}

// =============================================================================
// Ingredients Hook (for prep forms)
// =============================================================================

export function usePrepIngredients() {
  const ingredientsQuery = useQuery({
    queryKey: ['prep', 'ingredients'],
    queryFn: getIngredients,
  });

  return {
    ingredients: ingredientsQuery.data ?? [],
    loading: ingredientsQuery.isLoading,
    error: ingredientsQuery.error,
  };
}
