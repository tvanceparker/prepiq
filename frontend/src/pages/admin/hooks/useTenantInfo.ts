import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { getTenantInfo, updateTenantInfo } from '../../../api/admin';
export default function useTenantInfo() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ['tenantInfo'],
    queryFn: getTenantInfo,
    staleTime: 300000,
    retry: 1,
  });
  const mutation = useMutation({
    mutationFn: updateTenantInfo,
    onSuccess: info => client.setQueryData(['tenantInfo'], info),
  });
  return {
    info: query.data,
    loading: query.isLoading,
    error: query.error,
    retry: query.refetch,
    saveTenantInfo: mutation.mutateAsync,
  };
}
