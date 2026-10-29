import { get, put, post, del, patch } from './index';
import type {
  TenantInfoResponse,
  TenantInfoUpdateRequest,
  Employee,
  EmployeeWrite,
  Role,
} from '../interfaces/admin';

// ========== Tenant Info ==========
// Get tenant info
export const getTenantInfo = async (): Promise<TenantInfoResponse> => {
  return get('/admin/tenant_info');
};

// Update tenant info
export const updateTenantInfo = async (
  data: TenantInfoUpdateRequest
): Promise<TenantInfoResponse> => {
  return put('/admin/tenant_info', data);
};

// ========== Employee Management ==========
export const createEmployee = (data: EmployeeWrite) => post<Employee>('/admin/employees', data);
export const updateEmployee = (employeeId: string | number, data: EmployeeWrite) =>
  patch<Employee>(`/admin/employees/${employeeId}`, data);
export const disableEmployee = (employeeId: string | number) =>
  del(`/admin/employees/${employeeId}`);
export const getEmployees = () => get<Employee[]>('/admin/employees');
export const getRoles = () => get<Role[]>('/admin/roles');
