import { useState } from 'react';
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchActiveAlerts,
  fetchAllAlerts,
  acknowledgeAlert,
  resolveAlert,
  fixAlert,
} from '../../../api/alerts';
import type { AlertDto, FixAlertPayload } from '../../../interfaces/alerts';

export interface NormalizedAlert extends AlertDto {
  created_at?: string;
  status: string;
  severity: string;
  is_acknowledged: boolean;
  employee_id?: string | number | null;
  role?: string | null;
}

const coerceNullableValue = (value: unknown): string | number | null => {
  if (value == null) return null;
  return typeof value === 'string' || typeof value === 'number' ? value : String(value);
};

function normalizeAlert(alert: AlertDto): NormalizedAlert {
  return {
    ...alert,
    created_at: alert.date_created ?? alert.created_at,
    status: String(alert.status ?? '').toLowerCase(),
    is_acknowledged: alert.is_acknowledged ?? false,
    severity: alert.severity ? String(alert.severity).toLowerCase() : 'info',
    employee_id: coerceNullableValue(alert.employee_id),
    role: alert.role == null ? null : String(alert.role),
  };
}

const fixableAlertTypes: readonly string[] = [
  'DataQuality:NullOrZeroQuantity',
  'DataQuality:MissingChannel',
  'DataQuality:QuantityOutlier',
  'Inventory:DeductionFailed',
];
const isFixable = (alert: AlertDto) => fixableAlertTypes.includes(alert.alert_type);

interface UseAlertsFeedOptions {
  pageSize?: number;
}

export default function useAlertsFeed({ pageSize = 20 }: UseAlertsFeedOptions = {}) {
  const queryClient = useQueryClient();
  const [feedMode, setFeedMode] = useState<'active' | 'all'>('active');
  const [mutationError, setMutationError] = useState<string | null>(null);
  const query = useInfiniteQuery({
    queryKey: ['alerts', 'feed', feedMode, pageSize],
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      const fetchAlerts = feedMode === 'all' ? fetchAllAlerts : fetchActiveAlerts;
      return (await fetchAlerts(pageParam, pageSize)).map(normalizeAlert);
    },
    getNextPageParam: (lastPage, _pages, lastPageParam) =>
      lastPage.length === pageSize ? lastPageParam + pageSize : undefined,
  });

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['alerts'] }),
      queryClient.invalidateQueries({ queryKey: ['activeAlertCount'] }),
    ]);
  };

  const acknowledgeMutation = useMutation({ mutationFn: acknowledgeAlert, onSuccess: refresh });
  const resolveMutation = useMutation({ mutationFn: resolveAlert, onSuccess: refresh });
  const fixMutation = useMutation({
    mutationFn: ({ alertId, data }: { alertId: string | number; data: FixAlertPayload }) =>
      fixAlert(alertId, data),
    onSuccess: async () => {
      await Promise.all([
        refresh(),
        queryClient.invalidateQueries({ queryKey: ['inventory'] }),
        queryClient.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
        queryClient.invalidateQueries({ queryKey: ['prep', 'recommendations'] }),
      ]);
    },
  });

  // Failed requests retain the feed and reject so callers show success only
  // after the server has accepted the change.
  const runMutation = async (operation: () => Promise<unknown>, fallback: string) => {
    setMutationError(null);
    try {
      await operation();
    } catch (error) {
      setMutationError(error instanceof Error ? error.message : fallback);
      throw error;
    }
  };

  return {
    alerts: query.data?.pages.flat() ?? [],
    loading: query.isFetching,
    error: mutationError ?? query.error?.message ?? null,
    hasMore: query.hasNextPage,
    loadMore: () => {
      if (!query.isFetching && query.hasNextPage) void query.fetchNextPage();
    },
    acknowledge: (alertId: string | number) =>
      runMutation(() => acknowledgeMutation.mutateAsync(alertId), 'Failed to acknowledge alert'),
    resolve: (alertId: string | number) =>
      runMutation(() => resolveMutation.mutateAsync(alertId), 'Failed to resolve alert'),
    fix: (alertId: string | number, data: FixAlertPayload) =>
      runMutation(() => fixMutation.mutateAsync({ alertId, data }), 'Failed to fix alert'),
    isFixable,
    setFeedMode,
  } as const;
}
