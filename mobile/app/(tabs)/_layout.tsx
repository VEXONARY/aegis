import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs } from 'expo-router';
import { ActivityIndicator, ColorValue, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useSession } from '@/services/session';
import { theme } from '@/theme';

type IconName = keyof typeof Ionicons.glyphMap;

function tabIcon(active: IconName, idle: IconName) {
  return ({ color, focused }: { color: ColorValue; focused: boolean }) => (
    <Ionicons name={focused ? active : idle} size={23} color={typeof color === 'string' ? color : theme.colors.secondary} />
  );
}

export default function TabLayout() {
  const { ready, user } = useSession();
  const insets = useSafeAreaInsets();
  if (!ready) return <View style={styles.loading}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (!user) return <Redirect href="/login" />;
  return (
    <Tabs screenOptions={{
      headerShown: false,
      sceneStyle: { backgroundColor: theme.colors.background },
      tabBarActiveTintColor: theme.colors.secondary,
      tabBarInactiveTintColor: theme.colors.textMuted,
      tabBarLabelStyle: { fontSize: 12, fontWeight: '600' },
      tabBarStyle: {
        height: 64 + insets.bottom,
        paddingTop: 8,
        paddingBottom: Math.max(insets.bottom, 10),
        backgroundColor: theme.colors.surface,
        borderTopColor: theme.colors.border,
      },
    }}>
      <Tabs.Screen name="index" options={{ title: 'Mis bases', tabBarIcon: tabIcon('shield', 'shield-outline') }} />
      <Tabs.Screen name="connect" options={{ title: 'Agregar', tabBarIcon: tabIcon('add-circle', 'add-circle-outline') }} />
      <Tabs.Screen name="settings" options={{ title: 'Mi cuenta', tabBarIcon: tabIcon('person-circle', 'person-circle-outline') }} />
    </Tabs>
  );
}

const styles = StyleSheet.create({ loading: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background } });
