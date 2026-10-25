import { get, put, post, del, patch } from './index';
import type { TenantInfoResponse, TenantInfoUpdateRequest, Employee } from '../interfaces/admin';

// Tenant Info
export const getTenantInfo = (): Promise<TenantInfoResponse> => get('/admin/tenant_info');
export const updateTenantInfo = (data: TenantInfoUpdateRequest): Promise<TenantInfoResponse> =>
  put('/admin/tenant_info', data);

export const getRoles = () => get('/admin/roles');

// Employees
export const createEmployee = (data: any): Promise<Employee> => post('/admin/employees', data);
export const updateEmployee = (employeeId: string | number, data: any): Promise<Employee> =>
  patch(`/admin/employees/${employeeId}`, data);
export const disableEmployee = (employeeId: string | number) =>
  del(`/admin/employees/${employeeId}`);
export const getEmployees = (): Promise<Employee[]> => get('/admin/employees');
