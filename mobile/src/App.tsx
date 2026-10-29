import { NavigationContainer } from '@react-navigation/native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useMemo, useState } from 'react';
import { AccessibilityInfo } from 'react-native';
import 'react-native-gesture-handler';
import { en, registerTranslation } from 'react-native-paper-dates';
import { AuthProvider } from './contexts/AuthContext';
import { ThemeProvider, useAppTheme } from './contexts/ThemeContext';
import RootNavigator from './navigation/RootNavigator';
import { DarkTheme, LightTheme, darkTheme, lightTheme } from './theme';
import { PaperProvider } from './ui';
// Register English locale for date picker
registerTranslation('en', en);
const queryClient = new QueryClient();
function ThemedAppInner() {
  const { themeName } = useAppTheme();
  const isDark = themeName === 'dark';
  const navTheme = isDark ? DarkTheme : LightTheme;
  const [reduceMotion, setReduceMotion] = useState(false);
  useEffect(() => {
    void AccessibilityInfo.isReduceMotionEnabled().then(setReduceMotion);
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    return () => subscription.remove();
  }, []);
  const paperTheme = useMemo(
    () => ({ ...(isDark ? darkTheme : lightTheme), animation: { scale: reduceMotion ? 0 : 1 } }),
    [isDark, reduceMotion]
  );
  return (
    <PaperProvider theme={paperTheme}>
      <NavigationContainer theme={navTheme}>
        <StatusBar style={isDark ? 'light' : 'dark'} />
        <RootNavigator />
      </NavigationContainer>
    </PaperProvider>
  );
}
export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ThemeProvider>
          <ThemedAppInner />
        </ThemeProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}
