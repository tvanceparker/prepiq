import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  getPrepSchedule,
  getPrepRecommendations,
  createPrepSchedule,
  deletePrepSchedule,
  updatePrepSchedule,
} from '../../../api/prep';

export function usePrepSchedules(params: import('../../../api/prep').PrepScheduleParams = {}) {
  const query = useQuery({
    queryKey: ['prep', 'schedule', params],
    queryFn: () => getPrepSchedule(params),
  });
  return {
    data: query.data ?? [],
    loading: query.isLoading,
    error: query.error,
    refetch: query.refetch,
  };
}

function usePrepMutation<T>(mutationFn: (payload: T) => Promise<unknown>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['prep'] }),
        queryClient.invalidateQueries({ queryKey: ['inventory'] }),
        queryClient.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
        queryClient.invalidateQueries({ queryKey: ['alerts'] }),
        queryClient.invalidateQueries({ queryKey: ['activeAlertCount'] }),
      ]);
    },
  });
}

export function useCreatePrepSchedule() {
  const mutation = usePrepMutation(createPrepSchedule);
  return { create: mutation.mutateAsync, loading: mutation.isPending, error: mutation.error };
}

export function useUpdatePrepSchedule() {
  const mutation = usePrepMutation(updatePrepSchedule);
  return { update: mutation.mutateAsync, loading: mutation.isPending, error: mutation.error };
}

export function useDeletePrepSchedule() {
  const mutation = usePrepMutation(deletePrepSchedule);
  return { remove: mutation.mutateAsync, loading: mutation.isPending, error: mutation.error };
}

export function usePrepRecommendations() {
  return useQuery({ queryKey: ['prep', 'recommendations'], queryFn: getPrepRecommendations });
}
