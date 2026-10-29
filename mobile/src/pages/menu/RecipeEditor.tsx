import { createStyles } from '../../ui';
// src/pages/menu/RecipeEditor.tsx
import { ScrollView, View } from 'react-native';
import { ActivityIndicator, Button, Card, FAB, Snackbar, Text, useTheme } from '../../ui';
import RecipeCard from './components/RecipeCard';
import RecipeDialog from './components/RecipeDialog';
import { useRecipeEditor } from './hooks/useRecipeEditor';
export default function RecipeEditor() {
  const styles = useStyles();
  const theme = useTheme();
  const {
    recipes,
    ingredients,
    loading: isLoadingRecipes,
    ingredientsLoading,
    saving,
    dialogOpen,
    editingRecipe,
    snackbar,
    openCreate,
    openEdit,
    closeDialog,
    handleSave,
    handleDelete,
    dismissSnackbar,
  } = useRecipeEditor();
  return (
    <View style={[styles.container, { backgroundColor: theme.colors.background }]}>
      {/* Header */}
      <View style={styles.header}>
        <Text variant="headlineMedium" style={{ color: theme.colors.onBackground }}>
          Recipe Editor
        </Text>
        <Text variant="bodyMedium" style={{ color: theme.colors.onSurfaceVariant }}>
          Create and manage recipes with ingredients
        </Text>
      </View>

      {/* Content */}
      {isLoadingRecipes ? (
        <ActivityIndicator style={styles.loader} size="large" />
      ) : (recipes || []).length === 0 ? (
        <Card style={styles.emptyCard} mode="outlined">
          <Card.Content style={styles.emptyContent}>
            <Text variant="bodyLarge" style={{ color: theme.colors.onSurfaceVariant }}>
              No recipes yet
            </Text>
            <Button mode="contained" onPress={openCreate} style={{ marginTop: 16 }}>
              Create First Recipe
            </Button>
          </Card.Content>
        </Card>
      ) : (
        <ScrollView style={styles.scrollView} contentContainerStyle={styles.scrollContent}>
          {recipes?.map(recipe => (
            <RecipeCard key={recipe.recipe_id} recipe={recipe} onEdit={openEdit} />
          ))}
        </ScrollView>
      )}

      {/* FAB */}
      <FAB
        icon="plus"
        style={styles.fab}
        onPress={openCreate}
        label="Add Recipe"
        accessibilityLabel="Add"
      />

      {/* Dialog */}
      <RecipeDialog
        visible={dialogOpen}
        editingRecipe={editingRecipe}
        availableIngredients={ingredients || []}
        availableBatchRecipes={[]}
        ingredientsLoading={ingredientsLoading}
        saving={saving}
        onDismiss={closeDialog}
        onSave={handleSave}
        onDelete={editingRecipe ? handleDelete : undefined}
      />

      {/* Snackbar */}
      <Snackbar visible={snackbar.visible} onDismiss={dismissSnackbar} duration={3000}>
        {snackbar.message}
      </Snackbar>
    </View>
  );
}
const useStyles = createStyles(theme => ({
  container: {
    flex: 1,
  },
  header: {
    padding: 16,
    paddingBottom: 8,
  },
  loader: {
    flex: 1,
    justifyContent: 'center',
  },
  emptyCard: {
    margin: 16,
  },
  emptyContent: {
    alignItems: 'center',
    padding: 32,
  },
  scrollView: {
    flex: 1,
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 100,
  },
  fab: {
    position: 'absolute',
    right: 16,
    bottom: 16,
  },
}));
