import { useQuery } from '@tanstack/react-query';
import { getRestaurantSettings } from '../api/settings';

/** Shares the settings cache; server-owned demo metadata never grants access or changes behavior. */
export default function useDemoMode() {
  const query = useQuery({
    queryKey: ['restaurantSettings'],
    queryFn: getRestaurantSettings,
    staleTime: 300000,
  });
  return query.data?.settings?.prepiq_rolling_demo?.enabled === true;
}
