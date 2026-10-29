import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getRecipesWithIngredients,
  updateRecipeWithIngredients,
  createRecipeWithIngredients,
  deleteRecipe,
  getAllIngredients,
  getAllBatchRecipes,
  getRecipeUsage,
} from '../../../api/menu';
import type {
  RecipeSummary,
  RecipeEditorForm,
  ReferenceOption,
  RecipeComponentDraft,
} from '../../../interfaces/menu';
import { getErrorMessage } from '../../../utils/errors';
import { recipePayload } from './recipePayload';
const emptyRecipes: RecipeSummary[] = [];
const blankForm = (): RecipeEditorForm => ({ recipe_name: '', instructions: '', ingredients: [] });
export default function useRecipeForm() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['catalog', 'recipes'], queryFn: getRecipesWithIngredients });
  const ingredients = useQuery({
    queryKey: ['catalog', 'ingredientOptions'],
    queryFn: getAllIngredients,
  });
  const batches = useQuery({
    queryKey: ['catalog', 'batchRecipeOptions'],
    queryFn: getAllBatchRecipes,
  });
  const recipes = query.data ?? emptyRecipes;
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const selectedRecipeId = selectedId ?? recipes[0]?.recipe_id ?? null;
  const selectedRecipe = recipes.find(recipe => recipe.recipe_id === selectedRecipeId) ?? null;
  const [editorMode, setEditorMode] = useState<'view' | 'create' | 'edit'>('view');
  const [formData, setFormData] = useState<RecipeEditorForm>(blankForm);
  const [searchQuery, setSearchQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [actionError, setActionError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const usage = useQuery({
    queryKey: ['catalog', 'recipeUsage', selectedRecipeId],
    queryFn: () => getRecipeUsage(selectedRecipeId),
    enabled: Boolean(selectedRecipeId) && editorMode !== 'create',
  });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['catalog'] }),
      client.invalidateQueries({ queryKey: ['prep'] }),
      client.invalidateQueries({ queryKey: ['menu_items'] }),
    ]);
  const save = useMutation({
    mutationFn: async (form: RecipeEditorForm) => {
      const payload = recipePayload(form);
      return editorMode === 'edit'
        ? updateRecipeWithIngredients(selectedRecipeId, payload)
        : createRecipeWithIngredients(payload);
    },
    onSuccess: refresh,
  });
  const archive = useMutation({
    mutationFn: () => deleteRecipe(selectedRecipeId),
    onSuccess: refresh,
  });
  const saving = save.isPending || archive.isPending;
  const startCreate = () => {
    setActionError(null);
    setEditorMode('create');
    setFormData(blankForm());
  };
  const startEdit = (recipe = selectedRecipe) => {
    if (!recipe) return;
    setActionError(null);
    setSelectedId(recipe.recipe_id);
    setEditorMode('edit');
    setFormData({
      recipe_name: recipe.name,
      instructions: recipe.description ?? '',
      ingredients: recipe.ingredients.map(item => ({
        ...item,
        quantity: String(item.quantity),
        reference_id: String(item.reference_id),
      })),
    });
  };
  const saveRecipe = async () => {
    setActionError(null);
    try {
      const created: any = await save.mutateAsync(formData);
      if (created?.recipe_id) setSelectedId(created.recipe_id);
      setEditorMode('view');
      setMessage('Recipe saved.');
    } catch (error) {
      setActionError(getErrorMessage(error, 'Failed to save recipe.'));
    }
  };
  const archiveRecipe = async () => {
    setActionError(null);
    try {
      await archive.mutateAsync();
      setEditorMode('view');
      setMessage('Recipe archived.');
    } catch (error) {
      setActionError(getErrorMessage(error, 'Failed to archive recipe.'));
    }
  };
  const referenceOptions: ReferenceOption[] = [
    ...(ingredients.data ?? []).map(item => ({
      id: item.ingredient_id,
      name: item.name,
      unit: item.unit,
      type: 'ingredient' as const,
    })),
    ...(batches.data ?? []).map(item => ({
      id: item.batch_recipe_id,
      name: item.name,
      unit: item.yield_unit,
      type: 'batch' as const,
    })),
    ...recipes
      .filter(item => !(editorMode === 'edit' && item.recipe_id === selectedRecipeId))
      .map(item => ({ id: item.recipe_id, name: item.name, type: 'recipe' as const })),
  ];
  const filtered = useMemo(
    () =>
      recipes
        .filter(
          recipe =>
            [recipe.name, recipe.description, ...recipe.ingredients.map(item => item.name)].some(
              value => value?.toLowerCase().includes(searchQuery.trim().toLowerCase())
            ) &&
            (typeFilter === 'all' || recipe.ingredients.some(item => item.type === typeFilter))
        )
        .sort((a, b) => a.name.localeCompare(b.name)),
    [recipes, searchQuery, typeFilter]
  );
  const updateIngredientRow = (index: number, field: keyof RecipeComponentDraft, value: string) =>
    setFormData(current => ({
      ...current,
      ingredients: current.ingredients.map((item, position) =>
        position === index ? { ...item, [field]: value } : item
      ),
    }));
  return {
    recipes: filtered,
    allRecipes: recipes,
    selectedRecipe,
    selectedRecipeId,
    setSelectedRecipeId: (id: number) => {
      if (!saving) {
        setSelectedId(id);
        setEditorMode('view');
        setActionError(null);
      }
    },
    formData,
    setFormData,
    searchQuery,
    setSearchQuery,
    typeFilter,
    setTypeFilter,
    loading: query.isLoading,
    error: query.error,
    saving,
    optionsError: ingredients.error || batches.error,
    actionError,
    retry: () => Promise.all([query.refetch(), ingredients.refetch(), batches.refetch()]),
    saveRecipe,
    archiveRecipe,
    startCreate,
    startEdit,
    cancelEditing: () => {
      if (!saving) {
        setEditorMode('view');
        setActionError(null);
      }
    },
    editorMode,
    isEditing: editorMode !== 'view',
    usage: usage.data,
    usageError: usage.error,
    retryUsage: usage.refetch,
    referenceOptions,
    addIngredientRow: () =>
      setFormData(current => ({
        ...current,
        ingredients: [
          ...current.ingredients,
          { name: '', quantity: '', unit: '', type: 'ingredient', reference_id: '' },
        ],
      })),
    updateIngredientRow,
    applyReferenceOption: (index: number, option: ReferenceOption | null) =>
      setFormData(current => ({
        ...current,
        ingredients: current.ingredients.map((item, position) =>
          position === index
            ? {
                ...item,
                type: option?.type ?? item.type,
                reference_id: option ? String(option.id) : '',
                name: option?.name ?? '',
                unit:
                  option?.unit ||
                  (option?.type === item.type && String(option?.id) === item.reference_id
                    ? item.unit
                    : ''),
              }
            : item
        ),
      })),
    removeIngredientRow: (index: number) =>
      setFormData(current => ({
        ...current,
        ingredients: current.ingredients.filter((_, position) => position !== index),
      })),
    stats: {
      totalRecipes: recipes.length,
      totalComponents: recipes.reduce((sum, item) => sum + item.ingredients.length, 0),
      nestedRecipeCount: recipes.filter(item =>
        item.ingredients.some(component => component.type === 'recipe')
      ).length,
      batchBackedCount: recipes.filter(item =>
        item.ingredients.some(component => component.type === 'batch')
      ).length,
    },
    message,
    clearMessage: () => setMessage(''),
  };
}
