import {
  DarkTheme as NavigationDark,
  DefaultTheme as NavigationLight,
} from '@react-navigation/native';
import { MD3DarkTheme, MD3LightTheme, configureFonts } from 'react-native-paper';
import type { ConsoleTheme } from './ui/theme';
import { metrics, palettes, type Palette } from './ui/tokens';

function nativeTheme(dark: boolean, palette: Palette): ConsoleTheme {
  const base = dark ? MD3DarkTheme : MD3LightTheme;
  return {
    ...base,
    dark,
    roundness: metrics.radius,
    metrics,
    fonts: configureFonts({
      config: {
        bodyLarge: { ...base.fonts.bodyLarge, fontSize: 15, lineHeight: 22 },
        bodyMedium: { ...base.fonts.bodyMedium, fontSize: 14, lineHeight: 20 },
        bodySmall: { ...base.fonts.bodySmall, fontSize: 12, lineHeight: 18 },
        titleLarge: { ...base.fonts.titleLarge, fontSize: 22, lineHeight: 28, fontWeight: '600' },
        titleMedium: { ...base.fonts.titleMedium, fontSize: 16, lineHeight: 22, fontWeight: '600' },
        titleSmall: { ...base.fonts.titleSmall, fontSize: 14, lineHeight: 20, fontWeight: '600' },
        headlineLarge: { ...base.fonts.headlineLarge, fontSize: 28, lineHeight: 34 },
        headlineMedium: { ...base.fonts.headlineMedium, fontSize: 26, lineHeight: 32 },
        headlineSmall: { ...base.fonts.headlineSmall, fontSize: 24, lineHeight: 30 },
      },
    }),
    colors: {
      ...base.colors,
      ...palette,
      primary: palette.accent,
      onPrimary: palette.onAccent,
      primaryContainer: palette.accentSoft,
      onPrimaryContainer: palette.accent,
      secondary: palette.info,
      onSecondary: palette.surface,
      secondaryContainer: palette.infoContainer,
      onSecondaryContainer: palette.info,
      tertiary: palette.success,
      onTertiary: palette.surface,
      tertiaryContainer: palette.successContainer,
      onTertiaryContainer: palette.success,
      onBackground: palette.text,
      onSurface: palette.text,
      surfaceVariant: palette.raised,
      onSurfaceVariant: palette.muted,
      surfaceDisabled: palette.raised,
      onSurfaceDisabled: palette.muted,
      outline: palette.controlBorder,
      outlineVariant: palette.border,
      inverseSurface: palette.text,
      inverseOnSurface: palette.background,
      inversePrimary: dark ? palettes.light.accent : palettes.dark.accent,
      onError: palette.surface,
      onErrorContainer: palette.error,
      backdrop: palette.overlay,
      shadow: palette.background,
      scrim: palette.overlay,
      elevation: {
        level0: 'transparent',
        level1: palette.surface,
        level2: palette.raised,
        level3: palette.raised,
        level4: palette.hover,
        level5: palette.hover,
      },
    },
  };
}

export const lightTheme = nativeTheme(false, palettes.light);
export const darkTheme = nativeTheme(true, palettes.dark);

export const LightTheme = {
  ...NavigationLight,
  colors: {
    ...NavigationLight.colors,
    primary: palettes.light.accent,
    background: palettes.light.background,
    card: palettes.light.surface,
    text: palettes.light.text,
    border: palettes.light.border,
    notification: palettes.light.error,
  },
};
export const DarkTheme = {
  ...NavigationDark,
  colors: {
    ...NavigationDark.colors,
    primary: palettes.dark.accent,
    background: palettes.dark.background,
    card: palettes.dark.surface,
    text: palettes.dark.text,
    border: palettes.dark.border,
    notification: palettes.dark.error,
  },
};
