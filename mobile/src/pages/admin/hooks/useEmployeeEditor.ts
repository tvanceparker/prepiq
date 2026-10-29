import { useRef, useState } from 'react';
import type {
  CreateEmployeeRequest,
  Employee,
  RoleWithPermissions,
  UpdateEmployeeRequest,
} from '../../../interfaces/admin';
import {
  adminErrorMessage,
  employeeDraft,
  employeePayload,
  type EmployeeDraft,
} from '../employeeForm';

export interface EmployeeEditorOptions {
  employee: Employee | null;
  roles: RoleWithPermissions[];
  addEmployee: (data: CreateEmployeeRequest) => Promise<Employee>;
  editEmployee: (id: number, data: UpdateEmployeeRequest) => Promise<Employee>;
  onSaved: () => void;
  onClose: () => void;
}
export function useEmployeeEditor({
  employee,
  roles,
  addEmployee,
  editEmployee,
  onSaved,
  onClose,
}: EmployeeEditorOptions) {
  const [form, setForm] = useState(() => employeeDraft(employee));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const busy = useRef(false);
  const change = <K extends keyof EmployeeDraft>(field: K, value: EmployeeDraft[K]) => {
    if (!busy.current) setForm(previous => ({ ...previous, [field]: value }));
  };
  const close = () => {
    if (!busy.current) onClose();
  };
  const save = async () => {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError('');
    try {
      if (employee) await editEmployee(employee.employee_id, employeePayload(form, roles, false));
      else await addEmployee(employeePayload(form, roles, true));
      onSaved();
    } catch (failure) {
      setError(adminErrorMessage(failure));
    } finally {
      busy.current = false;
      setPending(false);
    }
  };
  return { form, pending, error, change, close, save };
}
