// src/interfaces/ui.ts
import type React from 'react';
import type { FeedbackTone } from '../ui/controls';

export interface PageHeaderProps {
  title: string;
  eyebrow?: string;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  actions?: React.ReactNode;
  compact?: boolean;
  className?: string;
}

export interface TooltipProps {
  children: React.ReactNode;
  content: React.ReactNode;
  className?: string;
}

export interface LabelWithTipProps {
  label: React.ReactNode;
  tipContent: React.ReactNode;
  className?: string;
}

export interface FormRowProps {
  label: React.ReactNode;
  type?: string;
  value: any;
  onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement> | any) => void;
  name: string;
  placeholder?: string;
  required?: boolean;
  disabled?: boolean;
  step?: number | string;
  min?: number | string;
  max?: number | string;
  error?: string;
  children?: React.ReactNode;
  toggleLabel?: React.ReactNode;
  toggleChecked?: boolean;
  onToggleChange?: (e: React.ChangeEvent<HTMLInputElement>, checked: boolean) => void;
  toggleClassName?: string;
}

export interface DateSelectorProps {
  label?: string;
  startDate: Date;
  endDate?: Date;
  onStartDateChange: (date: Date) => void;
  onEndDateChange?: (date: Date) => void;
  mode?: 'range' | 'single';
  direction?: 'forward' | 'backward';
  className?: string;
  disableFuture?: boolean;
}

export interface SnackbarState {
  open: boolean;
  message: string;
  severity: FeedbackTone;
}

export interface FilterItem<T extends string | number = string | number> {
  id: T;
  name: string;
}

export interface FilterButtonsProps<T extends string | number = string | number> {
  items: FilterItem<T>[];
  selectedItems: T[];
  setSelectedItems: (items: T[]) => void;
  label?: string;
  allLabel?: string;
}

export interface HintBoxProps {
  title?: React.ReactNode;
  children: React.ReactNode;
  link?: {
    href: string;
    label: string;
  };
}

export interface TagInputProps {
  disabled?: boolean;
  value?: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
}

export interface AnimatedCollapseProps {
  isOpen: boolean;
  children: React.ReactNode;
}

export interface InlineField {
  label: string;
  value: React.ReactNode;
}

export interface InlineFieldDisplayProps {
  fields?: InlineField[];
}
