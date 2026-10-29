import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getIngredientsWithSuppliers, upsertIngredient, deleteIngredient } from '../../../api/menu';
import type { Ingredient } from '../../../interfaces/inventory';
import { ingredientPayload } from '../catalogPayload';
const emptyIngredients: Ingredient[] = [];
export default function useIngredientForm() {
  const client = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState('');
  const query = useQuery({
    queryKey: ['catalog', 'ingredientsWithSuppliers'],
    queryFn: async () => (await getIngredientsWithSuppliers()) as Ingredient[],
  });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['catalog'] }),
      client.invalidateQueries({ queryKey: ['ingredient_names'] }),
      client.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
      client.invalidateQueries({ queryKey: ['ingredient_suppliers'] }),
    ]);
  const save = useMutation({
    mutationFn: (draft: Ingredient) => upsertIngredient(ingredientPayload(draft)),
    onSuccess: async (result: any) => {
      await refresh();
      setSelectedId(result.ingredient_id ?? result.ingredient?.ingredient_id ?? null);
    },
  });
  const remove = useMutation({
    mutationFn: deleteIngredient,
    onSuccess: async () => {
      await refresh();
      setSelectedId(null);
    },
  });
  const all = query.data ?? emptyIngredients;
  const ingredients = useMemo(
    () => all.filter(item => item.name.toLowerCase().includes(filter.trim().toLowerCase())),
    [all, filter]
  );
  return {
    ingredients,
    allIngredients: all,
    selectedIngredient: all.find(item => item.ingredient_id === selectedId) || null,
    setSelectedIngredient: (item: Ingredient | null) => setSelectedId(item?.ingredient_id ?? null),
    filter,
    setFilter,
    loading: query.isLoading,
    saving: save.isPending || remove.isPending,
    error: query.error,
    retry: query.refetch,
    saveIngredient: save.mutateAsync,
    removeIngredient: remove.mutateAsync,
  };
}
