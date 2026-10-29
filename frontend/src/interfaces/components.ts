// src/interfaces/components.ts

export interface SidebarProps {
  tier: string | null;
  onNavigate?: () => void;
  navigationLabel?: string;
}
