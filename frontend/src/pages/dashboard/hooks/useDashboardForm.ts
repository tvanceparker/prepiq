import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getMenuItems, createMenuItem, updateMenuItem } from '../../../api/dashboard';
import type { MenuItemDTO } from '../../../interfaces/dashboardInterfaceFrontend';

const menuKey = ['dashboard-menu-items'];

export function useDashboardForm() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: menuKey, queryFn: getMenuItems });
  const create = useMutation({
    mutationFn: (item: Partial<MenuItemDTO>) => createMenuItem(item),
    onSuccess: created => {
      client.setQueryData<MenuItemDTO[]>(menuKey, items => [
        ...(items || []),
        created as MenuItemDTO,
      ]);
    },
  });
  const edit = useMutation({
    mutationFn: ({ id, data }: { id: number; data: Partial<MenuItemDTO> }) =>
      updateMenuItem(id, data),
    onSuccess: (updated, { id }) => {
      client.setQueryData<MenuItemDTO[]>(menuKey, items =>
        (items || []).map(item => (item.menu_item_id === id ? (updated as MenuItemDTO) : item))
      );
    },
  });
  const resetErrors = () => {
    create.reset();
    edit.reset();
  };
  return {
    menuItems: query.data || [],
    loading: query.isLoading || create.isPending || edit.isPending,
    error: query.error || create.error || edit.error,
    retry: () => {
      resetErrors();
      return query.refetch();
    },
    addItem: (item: Partial<MenuItemDTO>) => {
      resetErrors();
      return create.mutateAsync(item);
    },
    editItem: (id: number, data: Partial<MenuItemDTO>) => {
      resetErrors();
      return edit.mutateAsync({ id, data });
    },
  };
}
