import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { deleteBatchRecipe, getBatchRecipeUsage } from '../../../api/prep';
import {
  useBatchRecipes,
  useIngredients,
  useCreateBatchRecipe,
  useUpdateBatchRecipe,
} from './useBatchRecipes';
export function useBatchRecipeWorkspace(selectedId: number | null) {
  const client = useQueryClient();
  const recipes = useBatchRecipes();
  const ingredients = useIngredients();
  const create = useCreateBatchRecipe();
  const update = useUpdateBatchRecipe();
  const usage = useQuery({
    queryKey: ['catalog', 'batchUsage', selectedId],
    queryFn: () => getBatchRecipeUsage(selectedId),
    enabled: Boolean(selectedId),
  });
  const archive = useMutation({
    mutationFn: deleteBatchRecipe,
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['catalog'] }),
        client.invalidateQueries({ queryKey: ['prep'] }),
      ]),
  });
  return {
    recipes,
    ingredients,
    create,
    update,
    usage,
    archive,
    pending: create.loading || update.loading || archive.isPending,
    retry: () => Promise.all([recipes.refetch(), ingredients.refetch()]),
  };
}
