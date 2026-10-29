import { TouchableOpacity, createStyles } from '../../../ui';
// src/pages/menu/components/MenuHintBox.tsx
import MaterialCommunityIcons from '@expo/vector-icons/MaterialCommunityIcons';
import { View } from 'react-native';
import { Avatar, Card, Text, useTheme } from '../../../ui';
interface MenuHintBoxProps {
  onNavigateToRecipes?: () => void;
}
export default function MenuHintBox({ onNavigateToRecipes }: MenuHintBoxProps) {
  const styles = useStyles();
  const theme = useTheme();
  return (
    <Card style={styles.card} mode="outlined">
      <Card.Content style={styles.content}>
        <View style={styles.iconContainer}>
          <Avatar.Icon
            size={44}
            icon="lightbulb-on"
            style={{ backgroundColor: theme.colors.warningContainer }}
            color={theme.colors.warning}
          />
        </View>
        <Text variant="titleSmall" style={styles.title}>
          Need a Recipe First?
        </Text>
        <Text
          variant="bodySmall"
          style={[styles.description, { color: theme.colors.onSurfaceVariant }]}
        >
          🧠 Before creating a menu item, make sure you've added your recipe using the{' '}
          <Text style={{ fontWeight: '700' }}>Recipe Editor</Text>. You'll link it here when
          building your menu item.
        </Text>
        {onNavigateToRecipes && (
          <TouchableOpacity onPress={onNavigateToRecipes} style={styles.linkContainer}>
            <Text style={[styles.link, { color: theme.colors.primary }]}>Go to Recipe Editor</Text>
            <MaterialCommunityIcons name="arrow-right" size={16} color={theme.colors.primary} />
          </TouchableOpacity>
        )}
      </Card.Content>
    </Card>
  );
}
const useStyles = createStyles(theme => ({
  card: {
    marginBottom: 16,
    borderColor: theme.colors.warning,
    backgroundColor: theme.colors.warningContainer,
  },
  content: {
    alignItems: 'center',
    paddingVertical: 16,
  },
  iconContainer: {
    marginBottom: 12,
  },
  title: {
    fontWeight: '700',
    marginBottom: 8,
    textAlign: 'center',
  },
  description: {
    textAlign: 'center',
    lineHeight: 20,
    paddingHorizontal: 8,
  },
  linkContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 12,
    gap: 4,
  },
  link: {
    fontWeight: '600',
  },
}));
