import { useMemo } from 'react';
import { StyleSheet, type ImageStyle, type TextStyle, type ViewStyle } from 'react-native';
import { useTheme as usePaperTheme, type MD3Theme } from 'react-native-paper';
import type { Palette } from './tokens';
import { metrics } from './tokens';

export type ConsoleTheme = MD3Theme & {
  colors: MD3Theme['colors'] & Palette;
  metrics: typeof metrics;
};
export function useTheme() {
  return usePaperTheme<ConsoleTheme>();
}

type NamedStyles<T> = { [Key in keyof T]: ViewStyle | TextStyle | ImageStyle };

/** Factories keep module-level styles responsive to appearance changes. */
export function createStyles<T extends NamedStyles<T>>(factory: (theme: ConsoleTheme) => T) {
  return function useStyles() {
    const theme = useTheme();
    return useMemo(() => StyleSheet.create(factory(theme)), [theme]);
  };
}

export function createValues<T>(factory: (theme: ConsoleTheme) => T) {
  return function useValues() {
    const theme = useTheme();
    return useMemo(() => factory(theme), [theme]);
  };
}
