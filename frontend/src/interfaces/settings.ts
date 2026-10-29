export type InventoryDeductionMode = 'eod' | 'real_time';

export type SalesObservationStatus = 'complete' | 'closed' | 'missing' | 'stockout' | 'unavailable';
export interface RestaurantSettings {
  settings?: {
    prepiq_rolling_demo?: { enabled: boolean; anchor_date?: string; version: number };
    sales_history_coverage?: { start_date: string; end_date: string };
    sales_observations?: Record<string, SalesObservationStatus>;
    [key: string]: unknown;
  };
  forecast_length: number;
  timezone?: string | null;
  eod_run_when_closed: boolean;
  eod_run_after_close_mins: number;
  sales_channels?: string[];
  latitude?: number | null;
  longitude?: number | null;
  inventory_deduction_mode: InventoryDeductionMode;
}

export interface AccountInfo {
  name: string;
  role?: string | null;
  email: string;
  phone?: string | null;
  preferences?: Record<string, any>;
  restaurant_name?: string | null;
  restaurant_latitude?: number | null;
  restaurant_longitude?: number | null;
}

export interface AccountSettingsFormData {
  current_password: string;
  new_email?: string;
  new_phone?: string;
  new_password?: string;
  confirm_password?: string;
  auto_logout_minutes: number;
  theme: 'light' | 'dark' | 'system';
}

export interface AccountSettingsFormErrors {
  current_password?: string;
  new_email?: string;
  new_phone?: string;
  new_password?: string;
  confirm_password?: string;
  auto_logout_minutes?: string;
  theme?: string;
}

export interface RestaurantSettingsFormData {
  forecast_length: number;
  timezone: string;
  eod_run_when_closed: boolean;
  eod_run_after_close_mins: number;
  sales_channels: string[];
  inventory_deduction_mode: InventoryDeductionMode;
}

export interface RestaurantSettingsFormErrors {
  forecast_length?: string;
  timezone?: string;
  eod_run_when_closed?: string;
  eod_run_after_close_mins?: string;
  sales_channels?: string;
  inventory_deduction_mode?: string;
}

export interface LabeledValueProps {
  label: string;
  value: string;
  buttonLabel?: string;
  onButtonClick?: () => void;
}
