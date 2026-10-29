import { useQuery } from '@tanstack/react-query';
import { getRestaurantSettings } from '../api/settings';

/** A server-provided notice, never an authorization or data-routing decision. */
export function useDemoMode(): boolean {
  const query = useQuery({
    queryKey: ['restaurantSettings'],
    queryFn: getRestaurantSettings,
    staleTime: 5 * 60 * 1000,
  });
  return query.data?.settings?.prepiq_rolling_demo?.enabled === true;
}
