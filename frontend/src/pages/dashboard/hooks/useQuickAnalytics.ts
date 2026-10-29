import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getQuickAnalytics } from '../../../api/dashboard';
export function useQuickAnalytics() {
  const [days, setDays] = useState(7);
  const query = useQuery({
    queryKey: ['quickAnalytics', days],
    queryFn: () => getQuickAnalytics(days),
  });
  return { days, setDays, query };
}
