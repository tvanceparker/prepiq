export type SubscriptionTier = 'basic' | 'full';

/** Normalize supported legacy values without granting unknown tiers access. */
export function normalizeSubscriptionTier(value: unknown): SubscriptionTier | null {
  if (typeof value !== 'string') return null;
  switch (value.trim().toLowerCase()) {
    case 'basic':
      return 'basic';
    case 'full':
    case 'pro':
    case 'master':
      return 'full';
    default:
      return null;
  }
}
