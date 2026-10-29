import React, { forwardRef } from 'react';
import {
  Pressable as NativePressable,
  TextInput as NativeTextInput,
  TouchableOpacity as NativeTouchableOpacity,
  type TextInputProps as NativeTextInputProps,
  type TextInputInstance,
  type PressableProps,
  type TouchableOpacityProps,
} from 'react-native';
import * as Paper from 'react-native-paper';
import { useTheme } from './theme';
import { metrics } from './tokens';
export * from 'react-native-paper';
export { createStyles, createValues, useTheme } from './theme';

export function Button(props: React.ComponentProps<typeof Paper.Button>) {
  return (
    <Paper.Button
      {...props}
      contentStyle={[props.contentStyle, { minHeight: metrics.controlHeight }]}
      style={[props.style, { borderRadius: metrics.radius }]}
    />
  );
}
export function IconButton(props: React.ComponentProps<typeof Paper.IconButton>) {
  return (
    <Paper.IconButton
      accessible={Boolean(props.onPress)}
      {...props}
      style={[
        props.style,
        {
          borderRadius: metrics.radius,
          width: metrics.controlHeight,
          height: metrics.controlHeight,
        },
      ]}
    />
  );
}
export function Chip(props: React.ComponentProps<typeof Paper.Chip>) {
  return (
    <Paper.Chip
      {...props}
      style={[
        { minHeight: metrics.controlHeight, justifyContent: 'center' },
        props.style,
        { borderRadius: metrics.radius },
      ]}
    />
  );
}
export const Card = Object.assign(
  function Card(props: React.ComponentProps<typeof Paper.Card>) {
    const { mode: _mode, elevation: _elevation, ...rest } = props;
    return (
      <Paper.Card
        {...rest}
        mode="outlined"
        style={[props.style, { borderRadius: metrics.radius, elevation: 0 }]}
      />
    );
  },
  {
    Content: Paper.Card.Content,
    Title: Paper.Card.Title,
    Cover: Paper.Card.Cover,
    Actions: Paper.Card.Actions,
  }
);
export function Surface(props: React.ComponentProps<typeof Paper.Surface>) {
  return <Paper.Surface {...props} elevation={0} />;
}
export const TextInput = Object.assign(
  function TextInput(props: React.ComponentProps<typeof Paper.TextInput>) {
    const theme = useTheme();
    return (
      <Paper.TextInput
        {...props}
        mode="outlined"
        outlineStyle={[{ borderRadius: metrics.radius }, props.outlineStyle]}
        style={[
          { minHeight: metrics.inputHeight, backgroundColor: theme.colors.surface },
          props.style,
        ]}
      />
    );
  },
  { Icon: Paper.TextInput.Icon, Affix: Paper.TextInput.Affix }
);
export function TouchableOpacity(props: TouchableOpacityProps) {
  return (
    <NativeTouchableOpacity
      accessibilityRole={props.onPress ? 'button' : undefined}
      {...props}
      style={[
        props.onPress
          ? {
              minHeight: metrics.controlHeight,
              minWidth: metrics.controlHeight,
              justifyContent: 'center',
            }
          : undefined,
        props.style,
      ]}
    />
  );
}
export function Pressable(props: PressableProps) {
  return (
    <NativePressable
      accessibilityRole={props.onPress ? 'button' : undefined}
      {...props}
      style={state => [
        { minHeight: metrics.controlHeight, minWidth: metrics.controlHeight },
        typeof props.style === 'function' ? props.style(state) : props.style,
      ]}
    />
  );
}
export const NativeInput = forwardRef<TextInputInstance, NativeTextInputProps>((props, ref) => {
  const theme = useTheme();
  return (
    <NativeTextInput
      {...props}
      ref={ref}
      placeholderTextColor={theme.colors.muted}
      selectionColor={theme.colors.accent}
      style={[
        {
          color: theme.colors.text,
          backgroundColor: theme.colors.surface,
          borderColor: theme.colors.controlBorder,
          minHeight: metrics.inputHeight,
          borderRadius: metrics.radius,
        },
        props.style,
      ]}
    />
  );
});
NativeInput.displayName = 'NativeInput';
export function Searchbar(props: React.ComponentProps<typeof Paper.Searchbar>) {
  const theme = useTheme();
  return (
    <Paper.Searchbar
      {...props}
      elevation={0}
      style={[
        { backgroundColor: theme.colors.raised },
        props.style,
        { borderRadius: metrics.radius, minHeight: metrics.inputHeight },
      ]}
    />
  );
}
export const Dialog = Object.assign(
  function Dialog(props: React.ComponentProps<typeof Paper.Dialog>) {
    return <Paper.Dialog {...props} style={[props.style, { borderRadius: metrics.radius }]} />;
  },
  {
    Title: Paper.Dialog.Title,
    Content: Paper.Dialog.Content,
    ScrollArea: Paper.Dialog.ScrollArea,
    Actions: Paper.Dialog.Actions,
    Icon: Paper.Dialog.Icon,
  }
);
export function Modal(props: React.ComponentProps<typeof Paper.Modal>) {
  const theme = useTheme();
  return (
    <Paper.Modal
      {...props}
      contentContainerStyle={[
        { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
        props.contentContainerStyle,
        { borderRadius: metrics.radius },
      ]}
    />
  );
}
export function FAB(props: React.ComponentProps<typeof Paper.FAB>) {
  const theme = useTheme();
  return (
    <Paper.FAB
      {...props}
      color={theme.colors.onPrimary}
      style={[props.style, { backgroundColor: theme.colors.primary, borderRadius: metrics.radius }]}
    />
  );
}
export function Snackbar(props: React.ComponentProps<typeof Paper.Snackbar>) {
  const theme = useTheme();
  return (
    <Paper.Snackbar
      {...props}
      theme={{
        colors: {
          inverseSurface: theme.colors.raised,
          inverseOnSurface: theme.colors.text,
          inversePrimary: theme.colors.accent,
        },
      }}
      style={[
        props.style,
        {
          backgroundColor: theme.colors.raised,
          borderColor: theme.colors.border,
          borderWidth: 1,
          borderRadius: metrics.radius,
        },
      ]}
    />
  );
}
export const Avatar = {
  ...Paper.Avatar,
  Icon: function AvatarIcon(props: React.ComponentProps<typeof Paper.Avatar.Icon>) {
    return <Paper.Avatar.Icon {...props} style={[props.style, { borderRadius: metrics.radius }]} />;
  },
};

export function Badge(props: React.ComponentProps<typeof Paper.Badge>) {
  const theme = useTheme();
  return (
    <Paper.Badge
      {...props}
      style={[
        props.style,
        { color: theme.colors.onPrimary, backgroundColor: theme.colors.primary },
      ]}
    />
  );
}
