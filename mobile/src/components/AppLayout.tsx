import React, { useContext, useEffect, useState } from 'react';
import { BackHandler, StyleSheet, View, useWindowDimensions } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AuthContext } from '../contexts/AuthContext';
import { useDemoMode } from '../hooks/useDemoMode';
import { IconButton, Pressable, Surface, Text, createStyles, useTheme } from '../ui';
import Sidebar from './Sidebar';
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const styles = useStyles();
  const theme = useTheme();
  const demoMode = useDemoMode();
  const { tier, user } = useContext(AuthContext);
  const [open, setOpen] = useState(true); // desktop sidebar expanded
  const [drawerVisible, setDrawerVisible] = useState(false); // mobile drawer
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const isMobile = width < 860;
  useEffect(() => {
    if (!drawerVisible) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      setDrawerVisible(false);
      return true;
    });
    return () => subscription.remove();
  }, [drawerVisible]);
  return (
    <View style={styles.root}>
      {!isMobile && open && (
        <Surface style={styles.sidebar} elevation={2}>
          <Sidebar tier={tier || 'basic'} />
        </Surface>
      )}
      <View
        importantForAccessibility={drawerVisible ? 'no-hide-descendants' : 'auto'}
        style={[styles.main, { backgroundColor: theme.colors.background }]}
      >
        <Surface
          style={[
            styles.header,
            {
              // ensure header appears below the status bar on phones
              paddingTop: (insets.top || 0) + 6,
              paddingBottom: 8,
              minHeight: 56 + (insets.top || 0),
            },
          ]}
          elevation={1}
        >
          {isMobile ? (
            <IconButton
              icon="menu"
              onPress={() => setDrawerVisible(true)}
              accessibilityLabel="Open navigation"
            />
          ) : (
            <IconButton
              icon={open ? 'backburger' : 'menu'}
              onPress={() => setOpen(o => !o)}
              accessibilityLabel="More options"
            />
          )}
          <Text variant="titleMedium" style={{ flex: 1 }}>
            PrepIQ
          </Text>
          <Text variant="bodySmall" numberOfLines={1}>
            {user?.name}
          </Text>
        </Surface>
        {demoMode && (
          <View
            style={{
              padding: 12,
              borderBottomWidth: 1,
              borderColor: theme.colors.border,
              backgroundColor: theme.colors.warningContainer,
            }}
          >
            <Text accessibilityLiveRegion="polite" style={{ color: theme.colors.warning }}>
              Demo workspace · Synthetic data refreshes daily. Changes to operational data are
              temporary.
            </Text>
          </View>
        )}
        <View style={styles.content}>{children}</View>
      </View>
      {isMobile && drawerVisible && (
        <View
          accessibilityViewIsModal
          onAccessibilityEscape={() => setDrawerVisible(false)}
          style={styles.drawerOverlay}
          pointerEvents="box-none"
        >
          {/* Render the panel first so it appears from the left, then the flexible backdrop */}
          <Surface
            style={[
              styles.drawerPanel,
              { paddingTop: (insets.top || 0) + 8, backgroundColor: theme.colors.surface },
            ]}
            elevation={4}
          >
            <View style={styles.drawerHeader}>
              <Text variant="titleMedium" style={{ flex: 1 }}>
                Menu
              </Text>
              <IconButton
                icon="close"
                onPress={() => setDrawerVisible(false)}
                accessibilityLabel="Close"
              />
            </View>
            <Sidebar tier={tier || 'basic'} onNavigate={() => setDrawerVisible(false)} />
          </Surface>
          <Pressable
            accessibilityLabel="Close navigation"
            style={styles.backdrop}
            onPress={() => setDrawerVisible(false)}
          />
        </View>
      )}
    </View>
  );
}
const useStyles = createStyles(theme => ({
  root: { flex: 1, flexDirection: 'row' },
  sidebar: { width: 260 },
  main: { flex: 1 },
  header: { minHeight: 48, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 4 },
  content: { flex: 1, padding: 12 },
  drawerOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    flexDirection: 'row',
    alignItems: 'flex-start',
  },
  backdrop: { flex: 1, alignSelf: 'stretch', backgroundColor: theme.colors.overlay },
  drawerPanel: {
    width: 280,
    height: '100%',
  },
  drawerHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderColor: theme.colors.outlineVariant,
  },
}));
