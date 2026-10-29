import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getRecipes,
  getMenuItems,
  getCategories,
  updateMenuItem,
  createMenuItem,
} from '../../../api/menu';
import type { MenuItem, MenuItemPayload } from '../../../interfaces/menu';
import { getErrorMessage } from '../../../utils/errors';

const emptyItems: MenuItem[] = [];
const blankForm = () => ({ menu_item_name: '', price: '', category: '', recipes: [] as number[] });
export default function useMenuForm() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['catalog', 'menuItems'], queryFn: getMenuItems });
  const recipes = useQuery({ queryKey: ['catalog', 'recipeOptions'], queryFn: getRecipes });
  const categories = useQuery({ queryKey: ['catalog', 'categories'], queryFn: getCategories });
  const menuItems = query.data ?? emptyItems;
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [editorMode, setEditorMode] = useState<'view' | 'create' | 'edit'>('view');
  const [formData, setFormData] = useState(blankForm);
  const [searchQuery, setSearchQuery] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [sortBy, setSortBy] = useState('category');
  const [actionError, setActionError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const selectedItemId =
    selectedId ?? menuItems.find(item => item.is_active || showInactive)?.menu_item_id ?? null;
  const selectedItem = menuItems.find(item => item.menu_item_id === selectedItemId) ?? null;
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['catalog'] }),
      client.invalidateQueries({ queryKey: ['menu_items'] }),
      client.invalidateQueries({ queryKey: ['menuItems'] }),
      client.invalidateQueries({ queryKey: ['dashboard'] }),
    ]);
  const mutation = useMutation({
    mutationFn: ({ id, payload }: { id?: number; payload: Partial<MenuItemPayload> }) =>
      id ? updateMenuItem(id, payload) : createMenuItem(payload as MenuItemPayload),
    onSuccess: refresh,
  });
  const startCreate = () => {
    setActionError(null);
    setEditorMode('create');
    setFormData(blankForm());
  };
  const startEdit = (item = selectedItem) => {
    if (!item) return;
    setActionError(null);
    setSelectedId(item.menu_item_id);
    setEditorMode('edit');
    setFormData({
      menu_item_name: item.menu_item_name,
      price: String(item.price),
      category: item.category ?? '',
      recipes: item.recipes.map(recipe => recipe.recipe_id),
    });
  };
  const cancelEditing = () => {
    if (!mutation.isPending) {
      setEditorMode('view');
      setActionError(null);
    }
  };
  const saveItem = async () => {
    setActionError(null);
    const price = Number(formData.price);
    if (
      !formData.menu_item_name.trim() ||
      formData.price.trim() === '' ||
      !Number.isFinite(price) ||
      price < 0
    ) {
      setActionError('Enter a menu item name and a finite, non-negative price.');
      return;
    }
    try {
      const saved = await mutation.mutateAsync({
        id: editorMode === 'edit' ? selectedItemId : undefined,
        payload: {
          name: formData.menu_item_name.trim(),
          price,
          category: formData.category.trim(),
          recipes: formData.recipes,
        },
      });
      if (saved?.menu_item_id) setSelectedId(saved.menu_item_id);
      setEditorMode('view');
      setMessage('Menu item saved.');
    } catch (error) {
      setActionError(getErrorMessage(error, 'Failed to save menu item.'));
    }
  };
  const setActive = async (active: boolean) => {
    if (!selectedItem) return;
    setActionError(null);
    try {
      await mutation.mutateAsync({ id: selectedItem.menu_item_id, payload: { is_active: active } });
      setEditorMode('view');
      setMessage(active ? 'Menu item reactivated.' : 'Menu item archived.');
    } catch (error) {
      setActionError(getErrorMessage(error, 'Failed to update menu item.'));
    }
  };
  const filtered = useMemo(
    () =>
      menuItems
        .filter(
          item =>
            (item.is_active || showInactive) &&
            [
              item.menu_item_name,
              item.category,
              ...item.recipes.map(recipe => recipe.recipe_name),
            ].some(value => value?.toLowerCase().includes(searchQuery.trim().toLowerCase()))
        )
        .sort((a, b) =>
          sortBy === 'name'
            ? a.menu_item_name.localeCompare(b.menu_item_name)
            : sortBy === 'recipes'
              ? b.recipes.length - a.recipes.length
              : (a.category ?? '').localeCompare(b.category ?? '') ||
                a.menu_item_name.localeCompare(b.menu_item_name)
        ),
    [menuItems, showInactive, searchQuery, sortBy]
  );
  return {
    menuItems: filtered,
    allMenuItems: menuItems,
    recipesList: recipes.data ?? [],
    categoriesList: categories.data ?? [],
    formData,
    setFormData,
    selectedItem,
    selectedItemId,
    setSelectedItemId: (id: number) => {
      if (!mutation.isPending) {
        setSelectedId(id);
        setEditorMode('view');
        setActionError(null);
      }
    },
    saveItem,
    archiveSelectedItem: () => setActive(false),
    reactivateSelectedItem: () => setActive(true),
    toggleRecipe: (id: number) =>
      setFormData(value => ({
        ...value,
        recipes: value.recipes.includes(id)
          ? value.recipes.filter(item => item !== id)
          : [...value.recipes, id],
      })),
    loading: query.isLoading,
    error: query.error,
    optionsError: recipes.error || categories.error,
    saving: mutation.isPending,
    retry: () => Promise.all([query.refetch(), recipes.refetch(), categories.refetch()]),
    actionError,
    message,
    clearMessage: () => setMessage(''),
    showInactive,
    setShowInactive,
    sortBy,
    setSortBy,
    searchQuery,
    setSearchQuery,
    stats: {
      totalItems: menuItems.length,
      activeItems: menuItems.filter(item => item.is_active).length,
      categoryCount: new Set(menuItems.map(item => item.category).filter(Boolean)).size,
      linkedRecipeCount: menuItems.reduce((sum, item) => sum + item.recipes.length, 0),
    },
    editorMode,
    isEditing: editorMode !== 'view',
    startCreate,
    startEdit,
    cancelEditing,
    selectedItemRecipes: selectedItem?.recipes ?? [],
  };
}
