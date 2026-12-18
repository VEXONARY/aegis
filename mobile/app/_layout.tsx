import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { FeedbackProvider } from '@/components/Feedback';
import { SessionProvider } from '@/services/session';
import { theme } from '@/theme';

export default function RootLayout() {
  return (
    <SafeAreaProvider style={{ backgroundColor: theme.colors.background }}>
      <SessionProvider>
        <FeedbackProvider>
          <StatusBar style="light" />
          <Stack screenOptions={{
            headerShown: false,
            contentStyle: { backgroundColor: theme.colors.background },
            headerStyle: { backgroundColor: theme.colors.background },
            headerTintColor: theme.colors.secondary,
            headerTitleStyle: { color: theme.colors.text, fontSize: 16, fontWeight: '700' },
            headerShadowVisible: false,
            headerBackTitle: 'Atrás',
          }}>
            <Stack.Screen name="index" />
            <Stack.Screen name="login" />
            <Stack.Screen name="register" options={{ headerShown: true, title: '' }} />
            <Stack.Screen name="verify" options={{ headerShown: true, title: '' }} />
            <Stack.Screen name="forgot-password" options={{ headerShown: true, title: '' }} />
            <Stack.Screen name="reset-password" options={{ headerShown: true, title: '' }} />
            <Stack.Screen name="(tabs)" />
            <Stack.Screen name="projects/new" options={{ headerShown: true, title: 'Conectar una base' }} />
            <Stack.Screen name="import/supabase" options={{ headerShown: true, title: 'Traer desde Supabase' }} />
            <Stack.Screen name="projects/[id]/edit" options={{ headerShown: true, title: 'Ajustes de la base' }} />
            <Stack.Screen name="projects/[id]" options={{ headerShown: true, title: '' }} />
          </Stack>
        </FeedbackProvider>
      </SessionProvider>
    </SafeAreaProvider>
  );
}
