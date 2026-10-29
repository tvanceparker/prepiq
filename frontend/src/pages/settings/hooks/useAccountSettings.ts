import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useContext } from 'react';
import { AuthContext } from '../../../contexts/AuthContext';
import {
  getAccountInfo,
  updateUserPreferences,
  updateEmail,
  updatePhone,
  changePassword,
} from '../../../api/settings';
import type { AccountInfo } from '../../../interfaces/settings';

export function useAccountSettings() {
  const queryClient = useQueryClient();
  const { preferences, setPreferences } = useContext(AuthContext);

  const {
    data: accountInfo,
    isLoading: loadingAccountInfo,
    error: errorAccountInfo,
    refetch: retry,
  } = useQuery<AccountInfo>({
    queryKey: ['accountInfo'],
    queryFn: getAccountInfo,
  });

  const savePreferencesMutation = useMutation({
    mutationFn: updateUserPreferences,
    onSuccess: updatedPreferences => {
      queryClient.setQueryData<AccountInfo>(['accountInfo'], old =>
        old ? { ...old, preferences: updatedPreferences } : old
      );
      setPreferences({ ...preferences, ...updatedPreferences });
    },
  });

  const updateEmailMutation = useMutation({
    mutationFn: updateEmail,
    onSuccess: (_, variables) => {
      queryClient.setQueryData<AccountInfo>(['accountInfo'], old =>
        old ? { ...old, email: variables.newEmail } : old
      );
    },
  });

  const updatePhoneMutation = useMutation({
    mutationFn: updatePhone,
    onSuccess: (_, variables) => {
      queryClient.setQueryData<AccountInfo>(['accountInfo'], old =>
        old ? { ...old, phone: variables.newPhone } : old
      );
    },
  });

  const changePasswordMutation = useMutation({
    mutationFn: changePassword,
  });

  return {
    retry,
    accountInfo,
    loadingAccountInfo,
    errorAccountInfo,

    updateLoading:
      savePreferencesMutation.isPending ||
      updateEmailMutation.isPending ||
      updatePhoneMutation.isPending ||
      changePasswordMutation.isPending,

    updateError:
      savePreferencesMutation.error ||
      updateEmailMutation.error ||
      updatePhoneMutation.error ||
      changePasswordMutation.error,

    savePreferences: savePreferencesMutation.mutateAsync,
    updateUserEmail: updateEmailMutation.mutateAsync,
    updateUserPhone: updatePhoneMutation.mutateAsync,
    changeUserPassword: changePasswordMutation.mutateAsync,
  };
}
