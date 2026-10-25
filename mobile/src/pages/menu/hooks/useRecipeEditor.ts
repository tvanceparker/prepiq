// src/pages/menu/hooks/useRecipeEditor.ts
import { useCallback, useState } from 'react';
import { useIngredients, useRecipes } from '../../../hooks/useMenu';
import type { Recipe, RecipeCreate } from '../../../interfaces/menu';

interface SnackbarState {
  visible: boolean;
  message: string;
}

export function useRecipeEditor() {
  // UI State
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingRecipe, setEditingRecipe] = useState<Recipe | null>(null);
  const [saving, setSaving] = useState(false);
  const [snackbar, setSnackbar] = useState<SnackbarState>({
    visible: false,
    message: '',
  });

  const { recipes, loading, createRecipe, updateRecipe, deleteRecipe } = useRecipes();
  const { ingredients, loading: ingredientsLoading } = useIngredients();

  // Open create dialog
  const openCreate = useCallback(() => {
    setEditingRecipe(null);
    setDialogOpen(true);
  }, []);

  // Open edit dialog
  const openEdit = useCallback((recipe: Recipe) => {
    setEditingRecipe(recipe);
    setDialogOpen(true);
  }, []);

  // Close dialog
  const closeDialog = useCallback(() => {
    setDialogOpen(false);
    setEditingRecipe(null);
  }, []);

  // Handle save
  const handleSave = useCallback(
    async (data: RecipeCreate) => {
      setSaving(true);
      try {
        const payload = {
          name: data.name,
          description: data.description,
          ingredients: data.ingredients,
        };

        if (editingRecipe) {
          await updateRecipe({
            id: editingRecipe.recipe_id,
            data: payload,
          });
          setSnackbar({ visible: true, message: 'Recipe updated successfully' });
        } else {
          await createRecipe(payload);
          setSnackbar({ visible: true, message: 'Recipe created successfully' });
        }
        setDialogOpen(false);
        setEditingRecipe(null);
      } catch (err: any) {
        setSnackbar({
          visible: true,
          message: err?.message || 'Failed to save recipe',
        });
      } finally {
        setSaving(false);
      }
    },
    [editingRecipe, createRecipe, updateRecipe]
  );

  // Handle delete
  const handleDelete = useCallback(async () => {
    if (!editingRecipe) return;

    setSaving(true);
    try {
      await deleteRecipe(editingRecipe.recipe_id);
      setSnackbar({ visible: true, message: 'Recipe deleted successfully' });
      setDialogOpen(false);
      setEditingRecipe(null);
    } catch (err: any) {
      setSnackbar({
        visible: true,
        message: err?.message || 'Failed to delete recipe',
      });
    } finally {
      setSaving(false);
    }
  }, [editingRecipe, deleteRecipe]);

  // Dismiss snackbar
  const dismissSnackbar = useCallback(() => {
    setSnackbar(prev => ({ ...prev, visible: false }));
  }, []);

  return {
    // Data
    recipes,
    ingredients,

    // Loading states
    loading,
    ingredientsLoading,
    saving,

    // UI state
    dialogOpen,
    editingRecipe,
    snackbar,

    // Actions
    openCreate,
    openEdit,
    closeDialog,
    handleSave,
    handleDelete,
    dismissSnackbar,
  };
}

export default useRecipeEditor;
