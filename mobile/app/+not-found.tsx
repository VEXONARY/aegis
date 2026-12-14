import { router, Stack } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
import { theme } from '@/theme';

export default function NotFoundScreen() {
  return (
    <>
      <Stack.Screen options={{ title: '', headerShown: true }} />
      <View style={styles.container}>
        <BrandMark size={72} glow />
        <Text style={styles.title}>Esta pantalla no existe</Text>
        <Text style={styles.text}>Puede que el enlace esté incompleto o que la página se haya movido.</Text>
        <View style={styles.action}><AppButton title="Ir a mis bases" icon="home-outline" onPress={() => router.replace('/')} /></View>
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, backgroundColor: theme.colors.background },
  title: { color: theme.colors.text, ...theme.type.title, marginTop: 22, textAlign: 'center' },
  text: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 8, textAlign: 'center', maxWidth: 340 },
  action: { marginTop: 24, minWidth: 220 },
});
