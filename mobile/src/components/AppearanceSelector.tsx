import { useContext } from 'react';
import { View } from 'react-native';
import { AuthContext } from '../contexts/AuthContext';
import { Chip, Text, useTheme } from '../ui';
export default function AppearanceSelector() {
  const { preferences, setPreferences } = useContext(AuthContext);
  const theme = useTheme();
  return (
    <View style={{ gap: 8, marginTop: 12 }}>
      <Text variant="labelMedium" style={{ color: theme.colors.muted }}>
        Appearance
      </Text>
      <View
        accessibilityRole="radiogroup"
        accessibilityLabel="Appearance"
        style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 4 }}
      >
        {(['dark', 'light', 'system'] as const).map(mode => (
          <Chip
            key={mode}
            accessibilityRole="radio"
            accessibilityState={{ checked: preferences.theme === mode }}
            selected={preferences.theme === mode}
            onPress={() => setPreferences({ ...preferences, theme: mode })}
          >
            {mode[0].toUpperCase() + mode.slice(1)}
          </Chip>
        ))}
      </View>
    </View>
  );
}
