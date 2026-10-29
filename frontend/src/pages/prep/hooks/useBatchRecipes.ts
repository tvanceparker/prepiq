import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  getBatchRecipes,
  getIngredients,
  createBatchRecipe,
  updateBatchRecipe,
} from '../../../api/prep';
import { batchRecipePayload } from './batchRecipePayload';
import type {
  BatchRecipe,
  IngredientOption,
  BatchRecipeFormState,
  BatchRecipePayload,
} from '../../../interfaces/prep';

type BatchDraft = BatchRecipeFormState | BatchRecipePayload;

export function useBatchRecipes() {
  const query = useQuery<BatchRecipe[]>({
    queryKey: ['catalog', 'batchRecipes'],
    queryFn: getBatchRecipes,
    refetchOnWindowFocus: false,
  });
  return {
    data: query.data ?? [],
    loading: query.isLoading,
    error: query.error,
    refetch: query.refetch,
  };
}

export function useIngredients() {
  const query = useQuery<IngredientOption[]>({
    queryKey: ['catalog', 'ingredientOptions'],
    queryFn: getIngredients,
  });
  return {
    data: query.data ?? [],
    loading: query.isLoading,
    error: query.error,
    refetch: query.refetch,
  };
}

function useBatchMutation<T, TResult>(mutationFn: (payload: T) => Promise<TResult>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['catalog'] }),
        queryClient.invalidateQueries({ queryKey: ['prep'] }),
        queryClient.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
      ]);
    },
  });
}

export function useCreateBatchRecipe() {
  const mutation = useBatchMutation((batchData: BatchDraft) =>
    createBatchRecipe(batchRecipePayload(batchData))
  );
  return { create: mutation.mutateAsync, loading: mutation.isPending, error: mutation.error };
}

export function useUpdateBatchRecipe() {
  const mutation = useBatchMutation(
    ({ batchRecipeId, updateData }: { batchRecipeId: number; updateData: BatchDraft }) =>
      updateBatchRecipe(batchRecipeId, batchRecipePayload(updateData))
  );
  return {
    update: (batchRecipeId: number, updateData: BatchDraft) =>
      mutation.mutateAsync({ batchRecipeId, updateData }),
    loading: mutation.isPending,
    error: mutation.error,
  };
}
