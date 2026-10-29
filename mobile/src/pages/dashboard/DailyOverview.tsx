import { useContext, useEffect, useState } from 'react';
import { View } from 'react-native';
import { AuthContext } from '../../contexts/AuthContext';
import type { DailyOverviewDTO, FullDailyOverviewDTO } from '../../interfaces/dashboard';
import { ActivityIndicator, Button, Snackbar, Text } from '../../ui';
import BasicOverviewMobile from './components/BasicOverviewMobile';
import FullOverviewMobile from './components/FullOverviewMobile';
import { useDailyOverview } from './hooks/useDailyOverview';
export default function DailyOverview(props: any) {
  const { tier } = useContext(AuthContext);
  const [snack, setSnack] = useState<{
    visible: boolean;
    message: string;
  }>({
    visible: false,
    message: '',
  });
  // Use route param 'refresh' to force a remount of hook by keying a state
  const refreshKey = props?.route?.params?.refresh
    ? String(props?.route?.params?.refresh)
    : 'stable';
  const { data, loading, error, refetch } = useDailyOverview(refreshKey);
  // If coming back from wizard with a toast request, show it
  useEffect(() => {
    const toast = props?.route?.params?.toast;
    if (toast) {
      setSnack({ visible: true, message: String(toast) });
      // clear so it doesn’t re-show on re-render
      props?.navigation?.setParams?.({ toast: undefined, refresh: undefined });
    }
  }, [props?.route?.params?.toast]);
  if (loading)
    return (
      <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
        <ActivityIndicator />
      </View>
    );
  if (error)
    return (
      <View style={{ padding: 16 }}>
        <Text>Error loading dashboard: {error.message}</Text>
        <Button onPress={() => refetch()}>Retry</Button>
      </View>
    );
  if (!data) return <Text>No overview is available.</Text>;
  switch (tier) {
    case 'basic':
      return (
        <>
          <BasicOverviewMobile data={data} navigation={props?.navigation} />
          <Snackbar
            visible={snack.visible}
            onDismiss={() => setSnack({ visible: false, message: '' })}
            duration={2500}
          >
            {snack.message}
          </Snackbar>
        </>
      );
    case 'full':
      return (
        <>
          {isFullOverview(data) ? (
            <FullOverviewMobile data={data} navigation={props?.navigation} />
          ) : (
            <Text>Full overview is unavailable.</Text>
          )}
          <Snackbar
            visible={snack.visible}
            onDismiss={() => setSnack({ visible: false, message: '' })}
            duration={2500}
          >
            {snack.message}
          </Snackbar>
        </>
      );
    default:
      return (
        <>
          <BasicOverviewMobile data={data} navigation={props?.navigation} />
          <Snackbar
            visible={snack.visible}
            onDismiss={() => setSnack({ visible: false, message: '' })}
            duration={2500}
          >
            {snack.message}
          </Snackbar>
        </>
      );
  }
}
function isFullOverview(data: DailyOverviewDTO): data is FullDailyOverviewDTO {
  return (
    'inventory_summary' in data && 'prep_tasks_today' in data && 'expected_deliveries_today' in data
  );
}
