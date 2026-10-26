import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  adjustInventory,
  fetchAllInventory,
  fetchLotInfo,
  fetchUsedUsageLogs,
  fetchWastedUsageLogs,
  getInventoryDeductionDiscrepancies,
  getIngredientsStockLevels,
  setInventoryCurrentStock,
} from '../../../api/inventory';

export function useInventoryTable() {
  const queryClient = useQueryClient();
  const inventory = useQuery({ queryKey: ['inventory', 'summary'], queryFn: fetchAllInventory });
  const stockLevels = useQuery({
    queryKey: ['ingredients_stock_levels'],
    queryFn: getIngredientsStockLevels,
  });
  const discrepancies = useQuery({
    queryKey: ['inventory', 'discrepancies'],
    queryFn: getInventoryDeductionDiscrepancies,
  });
  const refreshStock = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['inventory'] }),
      queryClient.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
      queryClient.invalidateQueries({ queryKey: ['alerts'] }),
      queryClient.invalidateQueries({ queryKey: ['activeAlertCount'] }),
      queryClient.invalidateQueries({ queryKey: ['prep', 'recommendations'] }),
    ]);
  };
  const adjustment = useMutation({ mutationFn: adjustInventory, onSuccess: refreshStock });
  const count = useMutation({ mutationFn: setInventoryCurrentStock, onSuccess: refreshStock });

  return {
    inventory: inventory.data ?? [],
    loading: inventory.isLoading,
    error: inventory.error,
    stockLevels: stockLevels.data ?? [],
    stockLoading: stockLevels.isLoading,
    stockError: stockLevels.error,
    discrepancies: discrepancies.data ?? [],
    discrepancyLoading: discrepancies.isLoading,
    discrepancyError: discrepancies.error,
    adjustInventory: adjustment.mutateAsync,
    setCurrentStock: count.mutateAsync,
    adjusting: adjustment.isPending || count.isPending,
    refreshInventory: inventory.refetch,
    refreshStockLevels: stockLevels.refetch,
    refreshDiscrepancies: discrepancies.refetch,
  };
}

export function useLotInfo(lotId: number | null) {
  const query = useQuery({
    queryKey: ['inventory', 'lot', lotId],
    queryFn: () => fetchLotInfo(lotId!),
    enabled: lotId != null,
  });
  return { lotInfo: query.data ?? null, loading: query.isLoading, error: query.error };
}

export function useUsedUsageLogs(lotId: number | null) {
  const query = useQuery({
    queryKey: ['inventory', 'lot', lotId, 'used'],
    queryFn: () => fetchUsedUsageLogs(lotId!),
    enabled: lotId != null,
  });
  return { usedLogs: query.data ?? [], loading: query.isLoading, error: query.error };
}

export function useWastedUsageLogs(lotId: number | null) {
  const query = useQuery({
    queryKey: ['inventory', 'lot', lotId, 'wasted'],
    queryFn: () => fetchWastedUsageLogs(lotId!),
    enabled: lotId != null,
  });
  return { wastedLogs: query.data ?? [], loading: query.isLoading, error: query.error };
}
