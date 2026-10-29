// src/interfaces/admin.ts

export type SubscriptionTier = 'basic' | 'full';
export type SubscriptionStatus = 'active' | 'inactive';

export interface DayHours {
  day: 'Monday' | 'Tuesday' | 'Wednesday' | 'Thursday' | 'Friday' | 'Saturday' | 'Sunday';
  open_time?: string; // e.g., "10:00"
  close_time?: string; // e.g., "22:00"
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
  expiry_date?: string; // ISO 8601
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
  onSave: (data: TenantInfoUpdateRequest) => Promise<void>;
  initialData: TenantInfoUpdateRequest;
}

export interface Role {
  role_id: number;
  name: string;
  description?: string;
}

// User Management
export interface Employee {
  employee_id: number;
  name: string;
  username: string;
  email: string;
  phone: string;
  role_id: number;
  is_active: boolean;
  pay_rate?: string | number | null;
  employment_type?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface UserManagementFormData {
  name: string;
  username: string;
  email: string;
  phone: string;
  role_id: number | string;
  is_active: boolean;
  pay_rate?: string;
  employment_type?: string;
  password?: string;
}

export interface UserManagementFormErrors {
  name?: string;
  username?: string;
  email?: string;
  phone?: string;
  role_id?: string;
}

export interface EmployeeWrite {
  name: string;
  username: string;
  email: string;
  phone: string | null;
  role_id: number;
  is_active?: boolean;
  pay_rate: number | null;
  employment_type: string;
  password?: string;
}
