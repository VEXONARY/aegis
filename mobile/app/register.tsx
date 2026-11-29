import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ApiError, api } from '@/services/api';
import { useSession } from '@/services/session';
import AppButton from '@/components/AppButton';
import AuthField from '@/components/AuthField';
import { theme } from '@/theme';

export default function RegisterScreen() {
  const { signIn } = useSession();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit() {
    setError('');
    if (!username.trim()) {
      setError('El usuario es obligatorio.');
      return;
    }
    if (password.length < 12) {
      setError('La contraseña debe tener al menos 12 caracteres.');
      return;
    }
    if (password !== confirmation) {
      setError('Las contraseñas no coinciden.');
      return;
    }
    setLoading(true);
    try {
      await signIn(await api.register(username.trim(), password));
      router.replace('/(tabs)');
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'No se pudo crear la cuenta. Inténtalo de nuevo.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={styles.keyboard} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.screen} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.brandMark}><Ionicons name="shield-checkmark" size={25} color={theme.colors.primary} /></View>
          <Text style={styles.eyebrow}>CONFIGURACIÓN EN UN MOMENTO</Text>
          <Text style={styles.title}>Crea tu cuenta</Text>
          <Text style={styles.subtitle}>Tu espacio privado para conectar bases y mantener tus copias a mano.</Text>
          <View style={styles.form}>
            <AuthField label="Usuario" value={username} onChangeText={setUsername} placeholder="Elige un nombre de usuario" icon="person-outline" textContentType="username" autoCapitalize="none" />
            <View style={styles.fieldGap} />
            <AuthField label="Contraseña" value={password} onChangeText={setPassword} placeholder="Crea una contraseña segura" icon="lock-closed-outline" secure textContentType="newPassword" autoCapitalize="none" hint={`${Math.min(password.length, 12)} de 12 caracteres mínimos`} />
            <View style={styles.fieldGap} />
            <AuthField label="Repite la contraseña" value={confirmation} onChangeText={setConfirmation} placeholder="Escríbela otra vez" icon="checkmark-circle-outline" secure textContentType="newPassword" autoCapitalize="none" hint={confirmation ? password === confirmation ? 'Las contraseñas coinciden' : 'Aún no coinciden' : undefined} />
          {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
          <View style={styles.submitButton}><AppButton title="Crear mi cuenta" icon="arrow-forward" loading={loading} disabled={!username.trim() || password.length < 12 || !confirmation || password !== confirmation} onPress={() => void submit()} /></View>
          <Pressable accessibilityRole="button" onPress={() => router.replace('/login')} style={styles.loginLink}>
            <Text style={styles.loginPrompt}>¿Ya tienes cuenta?</Text><Text style={styles.loginText}>Iniciar sesión</Text>
          </Pressable>
        </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  keyboard: { flex: 1 },
  screen: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 24, paddingVertical: 25 },
  brandMark: { width: 50, height: 50, borderRadius: 16, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 20 },
  eyebrow: { color: theme.colors.primary, fontSize: 10, fontWeight: '800', letterSpacing: 1.1, marginBottom: 9 },
  title: { color: theme.colors.text, fontSize: 30, lineHeight: 36, fontWeight: '800', letterSpacing: -0.6 },
  subtitle: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21, marginTop: 8, maxWidth: 340 },
  form: { marginTop: 20, padding: 17, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, ...theme.shadow.card },
  fieldGap: { height: 14 },
  submitButton: { marginTop: 19 },
  error: { color: theme.colors.danger, marginTop: 14, lineHeight: 20 },
  loginLink: { minHeight: 46, flexDirection: 'row', gap: 5, alignItems: 'center', justifyContent: 'center', marginTop: 5 },
  loginPrompt: { color: theme.colors.textSecondary, fontSize: 13 },
  loginText: { color: theme.colors.primary, fontSize: 13, fontWeight: '700' },
});
