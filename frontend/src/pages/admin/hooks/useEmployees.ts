import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createEmployee,
  updateEmployee,
  disableEmployee,
  getEmployees,
  getRoles,
} from '../../../api/admin';
import type { EmployeeWrite } from '../../../interfaces/admin';
export function useEmployees() {
  const client = useQueryClient();
  const employees = useQuery({ queryKey: ['employees'], queryFn: getEmployees, staleTime: 300000 });
  const roles = useQuery({ queryKey: ['roles', 'list'], queryFn: getRoles, staleTime: 300000 });
  const invalidate = () => {
    void client.invalidateQueries({ queryKey: ['employees'] });
  };
  const add = useMutation({ mutationFn: createEmployee, onSuccess: invalidate });
  const edit = useMutation({
    mutationFn: ({ id, data }: { id: number; data: EmployeeWrite }) => updateEmployee(id, data),
    onSuccess: invalidate,
  });
  const disable = useMutation({ mutationFn: disableEmployee, onSuccess: invalidate });
  return {
    employees: employees.data || [],
    roles: roles.data || [],
    loading: employees.isLoading || roles.isLoading,
    error: employees.error || roles.error,
    retry: () => {
      void employees.refetch();
      void roles.refetch();
    },
    addEmployee: add.mutateAsync,
    editEmployee: (id: number, data: EmployeeWrite) => edit.mutateAsync({ id, data }),
    removeEmployee: disable.mutateAsync,
  };
}
