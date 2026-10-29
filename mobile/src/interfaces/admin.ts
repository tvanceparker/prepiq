// Mobile admin interfaces (ported from web frontend)

export type SubscriptionTier = 'basic' | 'full';
export type SubscriptionStatus = 'active' | 'inactive';

export interface DayHours {
  day: 'Monday' | 'Tuesday' | 'Wednesday' | 'Thursday' | 'Friday' | 'Saturday' | 'Sunday';
  open_time?: string;
  close_time?: string;
  is_closed: boolean;
}

export interface TenantInfo {
  restaurant_id: number;
  name: string;
  phone?: string;
  email: string;
  address?: string;
  city?: string;
  state?: string;
  zip_code?: string;
  subscription_tier: SubscriptionTier;
  subscription_status: SubscriptionStatus;
  expiry_date?: string;
  hours_of_operation: DayHours[];
}

export interface TenantInfoUpdateRequest {
  name: string;
  phone?: string;
  email: string;
  address?: string;
  city?: string;
  state?: string;
  zip_code?: string;
  hours_of_operation: DayHours[];
}

export interface TenantInfoResponse extends TenantInfo {}

export interface TenantModalProps {
  visible: boolean;
  onClose: () => void;
  onExited?: () => void;
  onSave: (data: TenantInfoUpdateRequest) => Promise<void> | void;
  initialData: TenantInfoUpdateRequest;
  confirmDelete: boolean;
  setConfirmDelete: (value: boolean) => void;
}

export interface ActivityLogResponse {
  activity_id: number;
  employee_id?: number;
  employee_name?: string;
  action: string;
  details?: string;
  created_at: string;
}

export interface RolePermission {
  permission_id: number;
  name: string;
  description?: string;
}

export interface RoleWithPermissions {
  role_id: number | null;
  name: string;
  description?: string;
  permissions?: RolePermission[];
  permission_names?: string[]; // local editing convenience
}

export interface Employee {
  employee_id: number;
  name: string;
  email: string;
  username: string;
  phone?: string | null;
  pay_rate?: number | string | null;
  employment_type?: string | null;
  role_id: number | null;
  is_active: boolean;
}
// (duplicates below removed)

/** Canonical identity administration write contract; nullable create keys are still required. */
export interface EmployeeWrite {
  name: string;
  email: string;
  username: string;
  phone: string | null;
  role_id: number;
  pay_rate: number | null;
  employment_type: string;
  is_active?: boolean;
  password?: string;
}
export interface CreateEmployeeRequest extends Omit<EmployeeWrite, 'password' | 'is_active'> {
  password: string;
}
export type UpdateEmployeeRequest = Partial<EmployeeWrite>;
