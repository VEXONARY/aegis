import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import { useFeedback } from '@/components/Feedback';
import { useSession } from '@/services/session';
import { friendlyError } from '@/services/messages';
import { theme } from '@/theme';

export default function ProfileScreen() {
  const { ready, user, request, updateUser } = useSession();
  const { notify } = useFeedback();
  const [username, setUsername] = useState(user?.username ?? '');
  const [savingName, setSavingName] = useState(false);

  useEffect(() => {
    if (user) setUsername(user.username);
  }, [user?.username]);

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (!user) return <Redirect href="/welcome" />;

  async function saveUsername() {
    const value = username.trim();
    if (!value || value === user.username) return;
    setSavingName(true);
    try {
      const result = await request<{ username: string }>('/auth/profile', {
        method: 'PATCH', body: JSON.stringify({ username: value }),
      });
      updateUser({ ...user, username: result.username });
      notify('success', 'Nombre actualizado');
    } catch (error) {
      notify('danger', 'No pudimos guardar el nombre', friendlyError(error));
    } finally {
      setSavingName(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            <Pressable accessibilityRole="button" onPress={() => router.back()} style={styles.back}>
              <Ionicons name="chevron-back" size={20} color={theme.colors.secondary} />
              <Text style={styles.backText}>Mi cuenta</Text>
            </Pressable>
            <Text style={styles.title}>Perfil</Text>

            <FormSection title="Nombre de usuario" subtitle="Este nombre aparece en tu cuenta.">
              <Field
                label="Nombre de usuario"
                value={username}
                onChangeText={setUsername}
                placeholder="Tu nombre de usuario"
                hint="3–32 caracteres; letras, números, punto, guion o guion bajo."
                autoComplete="username"
                textContentType="username"
                maxLength={32}
              />
              <AppButton
                title="Guardar nombre"
                loadingTitle="Guardando…"
                icon="checkmark"
                size="compact"
                loading={savingName}
                disabled={!username.trim() || username.trim() === user.username}
                onPress={() => void saveUsername()}
              />
            </FormSection>

          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 8, paddingBottom: 36 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  back: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 2, paddingRight: 12 },
  backText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  title: { color: theme.colors.text, ...theme.type.display, marginBottom: 18 },
});
