import { useQuery } from '@tanstack/react-query';
import {
  getStockMovements,
  getInventoryDiscrepancyHistory,
  getIngredientNames,
} from '../../../api/inventory';

export function useStockMovements(startDate: string, endDate: string, ingredientId?: number) {
  const ingredients = useQuery({ queryKey: ['ingredient_names'], queryFn: getIngredientNames });
  const enabled = Boolean(startDate && endDate && startDate <= endDate);
  const movements = useQuery({
    queryKey: ['inventory', 'movements', startDate, endDate, ingredientId],
    queryFn: () => getStockMovements(startDate, endDate, ingredientId),
    enabled,
  });
  const history = useQuery({
    queryKey: ['inventory', 'discrepancy-history', startDate, endDate, ingredientId],
    queryFn: () => getInventoryDiscrepancyHistory(startDate, endDate, ingredientId),
    enabled,
  });
  return {
    ingredientOptions: ingredients.data ?? [],
    movements: movements.data ?? [],
    historyItems: history.data ?? [],
    loading: movements.isLoading,
    historyLoading: history.isLoading,
    error: !enabled
      ? 'Choose a valid date range.'
      : (movements.error?.message ?? ingredients.error?.message),
    historyError: !enabled
      ? 'Choose a valid date range.'
      : (history.error?.message ?? ingredients.error?.message),
    refreshData: () => {
      void ingredients.refetch();
      if (enabled) void Promise.all([movements.refetch(), history.refetch()]);
    },
  };
}
