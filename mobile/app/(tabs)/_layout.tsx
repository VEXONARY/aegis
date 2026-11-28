import { Tabs } from 'expo-router';
import { Redirect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function TabLayout() {
  const { ready, user } = useSession();
  if (!ready) return <View style={styles.loading}><ActivityIndicator color={theme.colors.primary} /></View>;
  if (!user) return <Redirect href="/login" />;
  return (
    <Tabs screenOptions={{
      headerShown: false,
      tabBarActiveTintColor: theme.colors.primary,
      tabBarInactiveTintColor: theme.colors.textMuted,
      tabBarLabelStyle: { fontSize: 11, fontWeight: '600', marginTop: 2 },
      tabBarStyle: { height: 68, paddingTop: 8, paddingBottom: 8, backgroundColor: theme.colors.surface, borderTopColor: theme.colors.border },
    }}>
      <Tabs.Screen
        name="index"
        options={{ title: 'Inicio', tabBarIcon: ({ color, focused }) => <Ionicons name={focused ? 'home' : 'home-outline'} size={21} color={typeof color === 'string' ? color : theme.colors.primary} /> }}
      />
      <Tabs.Screen
        name="connect"
        options={{ title: 'Agregar', tabBarIcon: ({ color, focused }) => <Ionicons name={focused ? 'add-circle' : 'add-circle-outline'} size={22} color={typeof color === 'string' ? color : theme.colors.primary} /> }}
      />
      <Tabs.Screen
        name="settings"
        options={{ title: 'Cuenta', tabBarIcon: ({ color, focused }) => <Ionicons name={focused ? 'person-circle' : 'person-circle-outline'} size={22} color={typeof color === 'string' ? color : theme.colors.primary} /> }}
      />
    </Tabs>
  );
}

const styles = StyleSheet.create({ loading: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background } });
