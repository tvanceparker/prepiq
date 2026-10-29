import type {
  CreateEmployeeRequest,
  Employee,
  RoleWithPermissions,
  TenantInfoResponse,
  TenantInfoUpdateRequest,
  UpdateEmployeeRequest,
} from '../interfaces/admin';
import { del, get, patch, post, put } from './index';

// Tenant Info
export const getTenantInfo = (): Promise<TenantInfoResponse> => get('/admin/tenant_info');
export const updateTenantInfo = (data: TenantInfoUpdateRequest): Promise<TenantInfoResponse> =>
  put('/admin/tenant_info', data);

export const getRoles = () => get<RoleWithPermissions[]>('/admin/roles');

// Employees
export const createEmployee = (data: CreateEmployeeRequest): Promise<Employee> =>
  post('/admin/employees', data);
export const updateEmployee = (
  employeeId: string | number,
  data: UpdateEmployeeRequest
): Promise<Employee> => patch(`/admin/employees/${employeeId}`, data);
export const disableEmployee = (employeeId: string | number) =>
  del(`/admin/employees/${employeeId}`);
export const getEmployees = (): Promise<Employee[]> => get('/admin/employees');
