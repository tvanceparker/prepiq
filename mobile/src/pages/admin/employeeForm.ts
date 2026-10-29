import type {
  CreateEmployeeRequest,
  Employee,
  RoleWithPermissions,
  UpdateEmployeeRequest,
} from '../../interfaces/admin';

export interface EmployeeDraft {
  name: string;
  email: string;
  username: string;
  phone: string;
  role_id: number | null;
  pay_rate: string;
  employment_type: string;
  password: string;
  is_active: boolean;
}
export function employeeDraft(employee: Employee | null): EmployeeDraft {
  return {
    name: employee?.name || '',
    email: employee?.email || '',
    username: employee?.username || '',
    phone: employee?.phone || '',
    role_id: employee?.role_id ?? null,
    pay_rate: employee?.pay_rate == null ? '' : String(employee.pay_rate),
    employment_type: employee?.employment_type || 'hourly',
    password: '',
    is_active: employee?.is_active ?? true,
  };
}
export function employeePayload(
  form: EmployeeDraft,
  roles: RoleWithPermissions[],
  creating: true
): CreateEmployeeRequest;
export function employeePayload(
  form: EmployeeDraft,
  roles: RoleWithPermissions[],
  creating: false
): UpdateEmployeeRequest;
export function employeePayload(
  form: EmployeeDraft,
  roles: RoleWithPermissions[],
  creating: boolean
): CreateEmployeeRequest | UpdateEmployeeRequest {
  if (!form.name.trim() || !form.username.trim())
    throw new Error('Name and username are required.');
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim()))
    throw new Error('Enter a valid email address.');
  if (
    form.role_id === null ||
    !Number.isInteger(form.role_id) ||
    form.role_id <= 0 ||
    !roles.some(role => role.role_id === form.role_id)
  )
    throw new Error('Choose a role.');
  if (creating && !form.password) throw new Error('A password is required for a new account.');
  const rate = form.pay_rate.trim() === '' ? null : Number(form.pay_rate);
  if (rate !== null && (!Number.isFinite(rate) || rate < 0))
    throw new Error('Pay rate must be a finite non-negative amount.');
  const fields = {
    name: form.name.trim(),
    email: form.email.trim(),
    username: form.username.trim(),
    phone: form.phone.trim() || null,
    role_id: form.role_id,
    pay_rate: rate,
    employment_type: form.employment_type.trim() || 'hourly',
  };
  return creating
    ? { ...fields, password: form.password }
    : {
        ...fields,
        is_active: form.is_active,
        ...(form.password ? { password: form.password } : {}),
      };
}
export function adminErrorMessage(error: unknown): string {
  const response = error as { response?: { data?: { detail?: unknown } }; message?: string };
  const detail = response?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail))
    return detail.map(row => String(row?.msg || 'Invalid field')).join('\n');
  return error instanceof Error ? error.message : response?.message || 'Unable to save changes.';
}
