// src/interfaces/components.ts
import type React from 'react';

export interface ModalBaseProps {
  visible: boolean;
  onClose: () => void;
  onExited?: () => void;
  title?: React.ReactNode;
  onSave?: () => void;
  onDelete?: () => void;
  saveDisabled?: boolean;
  confirmDelete?: boolean;
  setConfirmDelete?: (v: boolean) => void;
  children?: React.ReactNode;
}

export interface SidebarProps {
  tier: string | null;
  onNavigate?: () => void;
  navigationLabel?: string;
}
