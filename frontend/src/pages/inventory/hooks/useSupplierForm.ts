import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchAllSuppliers,
  updateSupplier,
  updateIngredientSupplier,
  createSupplier,
  createIngredientSupplier,
  getIngredientNames,
} from '../../../api/inventory';
import type { SupplierRecord } from '../../../interfaces/inventory';
import { supplierPayload, offerPayload } from '../catalogPayload';
export const useSupplierForm = () => {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['catalog', 'suppliers'],
    queryFn: async () => {
      const result: any = await fetchAllSuppliers();
      if (result?.success === false) throw new Error(result.message || 'Failed to load suppliers.');
      return (Array.isArray(result) ? result : result.data || []) as SupplierRecord[];
    },
  });
  const ingredients = useQuery({ queryKey: ['ingredient_names'], queryFn: getIngredientNames });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['catalog'] }),
      client.invalidateQueries({ queryKey: ['ingredient_suppliers'] }),
      client.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
    ]);
  const supplier = useMutation({
    mutationFn: async (draft: Record<string, any>) => {
      const payload = supplierPayload(draft);
      return draft.supplier_id ? updateSupplier(payload) : createSupplier(payload);
    },
    onSuccess: refresh,
  });
  const offer = useMutation({
    mutationFn: async (draft: Record<string, any>) => {
      const payload = offerPayload(draft);
      return draft.ingredient_supplier_id
        ? updateIngredientSupplier(payload)
        : createIngredientSupplier(Number(draft.supplier_id), payload);
    },
    onSuccess: refresh,
  });
  return {
    suppliers: query.data || [],
    loading: query.isLoading,
    error: query.error,
    loadSuppliers: query.refetch,
    ingredientOptions: ingredients.data || [],
    ingredientError: ingredients.error,
    retryIngredients: ingredients.refetch,
    saveSupplier: supplier.mutateAsync,
    savingSupplier: supplier.isPending,
    saveIngredientSupplier: offer.mutateAsync,
    savingIngredient: offer.isPending,
  };
};
