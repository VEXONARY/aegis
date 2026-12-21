import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import PasswordRequirements from '@/components/PasswordRequirements';
import { useFeedback } from '@/components/Feedback';
import { friendlyError } from '@/services/messages';
import { passwordIsStrong } from '@/services/passwordRules';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function ChangePasswordScreen() {
  const { ready, user, request, signOut } = useSession();
  const { notify } = useFeedback();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [saving, setSaving] = useState(false);

  if (!ready) return <View style={styles.loader} />;
  if (!user) return <Redirect href="/welcome" />;

  const canSave = Boolean(currentPassword) && passwordIsStrong(newPassword) && newPassword === confirmation;

  async function changePassword() {
    if (!canSave) return;
    setSaving(true);
    try {
      await request<{ ok: boolean; detail: string }>('/auth/change-password', {
        method: 'POST', body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      await signOut();
      router.replace('/login');
      notify('success', 'Contraseña actualizada', 'Inicia sesión con tu nueva contraseña.');
    } catch (error) {
      notify('danger', 'No pudimos cambiar la contraseña', friendlyError(error));
    } finally {
      setSaving(false);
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
            <Text style={styles.title}>Contraseña</Text>
            <FormSection title="Cambiar contraseña" subtitle="Confirma tu contraseña actual para continuar.">
              <Field label="Contraseña actual" value={currentPassword} onChangeText={setCurrentPassword} secure textContentType="password" autoComplete="current-password" />
              <Field label="Nueva contraseña" value={newPassword} onChangeText={setNewPassword} secure textContentType="newPassword" autoComplete="new-password" />
              <Field label="Repite la contraseña" value={confirmation} onChangeText={setConfirmation} secure textContentType="newPassword" returnKeyType="done" />
              <PasswordRequirements password={newPassword} confirmation={confirmation} />
              <AppButton
                title="Guardar contraseña"
                loadingTitle="Actualizando…"
                icon="checkmark"
                size="compact"
                loading={saving}
                disabled={!canSave}
                onPress={() => void changePassword()}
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
  loader: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 8, paddingBottom: 36 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  back: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 2, paddingRight: 12 },
  backText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  title: { color: theme.colors.text, ...theme.type.display, marginBottom: 18 },
});
