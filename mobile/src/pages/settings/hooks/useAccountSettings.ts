import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useContext } from 'react';
import {
  changePassword,
  getAccountInfo,
  updateEmail,
  updatePhone,
  updateUserPreferences,
} from '../../../api/settings';
import { AuthContext } from '../../../contexts/AuthContext';
import type { AccountInfo } from '../../../interfaces/settings';
import { normalizePreferences } from '../../../utils/appearance';
export function useAccountSettings() {
  const queryClient = useQueryClient();
  const { preferences, setPreferences } = useContext(AuthContext);
  const {
    data: accountInfo,
    isLoading: loadingAccountInfo,
    error: errorAccountInfo,
  } = useQuery<AccountInfo>({
    queryKey: ['accountInfo'],
    queryFn: getAccountInfo,
  });
  const savePreferencesMutation = useMutation({
    mutationFn: updateUserPreferences,
    onSuccess: (updatedPreferences: any) => {
      setPreferences(normalizePreferences(updatedPreferences, preferences));
      queryClient.setQueryData(['accountInfo'], (old: any) => ({
        ...(old || {}),
        preferences: updatedPreferences,
      }));
    },
  });
  const updateEmailMutation = useMutation({
    mutationFn: updateEmail,
    onSuccess: (_, variables: any) => {
      queryClient.setQueryData(['accountInfo'], (old: any) => ({
        ...(old || {}),
        email: variables.newEmail,
      }));
    },
  });
  const updatePhoneMutation = useMutation({
    mutationFn: updatePhone,
    onSuccess: (_, variables: any) => {
      queryClient.setQueryData(['accountInfo'], (old: any) => ({
        ...(old || {}),
        phone: variables.newPhone,
      }));
    },
  });
  const changePasswordMutation = useMutation({ mutationFn: changePassword });
  return {
    accountInfo,
    loadingAccountInfo,
    errorAccountInfo,
    updateLoading:
      savePreferencesMutation.status === 'pending' ||
      updateEmailMutation.status === 'pending' ||
      updatePhoneMutation.status === 'pending' ||
      changePasswordMutation.status === 'pending',
    updateError:
      (savePreferencesMutation.error as any) ||
      (updateEmailMutation.error as any) ||
      (updatePhoneMutation.error as any) ||
      (changePasswordMutation.error as any),
    savePreferences: savePreferencesMutation.mutateAsync,
    updateUserEmail: updateEmailMutation.mutateAsync,
    updateUserPhone: updatePhoneMutation.mutateAsync,
    changeUserPassword: changePasswordMutation.mutateAsync,
  };
}
