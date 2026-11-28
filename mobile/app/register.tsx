import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ApiError, api } from '@/services/api';
import { useSession } from '@/services/session';
import AppButton from '@/components/AppButton';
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
      <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={styles.brandMark}><Ionicons name="shield-checkmark" size={26} color={theme.colors.primary} /></View>
        <Text style={styles.eyebrow}>TU ESPACIO PRIVADO</Text>
        <Text style={styles.title}>Crea tu cuenta</Text>
        <Text style={styles.subtitle}>Tus conexiones y copias se sincronizarán al iniciar sesión en tus dispositivos.</Text>
        <View style={styles.form}>
          <Text style={styles.label}>Usuario</Text>
          <TextInput value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} textContentType="username" placeholder="Elige un usuario" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Usuario" />
          <Text style={[styles.label, styles.secondLabel]}>Contraseña</Text>
          <TextInput value={password} onChangeText={setPassword} secureTextEntry textContentType="newPassword" placeholder="Mínimo 12 caracteres" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Contraseña" />
          <Text style={[styles.label, styles.secondLabel]}>Confirma la contraseña</Text>
          <TextInput value={confirmation} onChangeText={setConfirmation} secureTextEntry textContentType="newPassword" placeholder="Escríbela de nuevo" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Confirmación de contraseña" />
          {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
          <AppButton title="Crear cuenta" icon="arrow-forward" loading={loading} disabled={!username.trim() || password.length < 12 || !confirmation} onPress={() => void submit()} />
          <Pressable accessibilityRole="button" onPress={() => router.replace('/login')} style={styles.loginLink}>
            <Text style={styles.loginText}>Ya tengo cuenta · Iniciar sesión</Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  screen: { flex: 1, justifyContent: 'center', paddingHorizontal: 28, paddingVertical: 28 },
  brandMark: { width: 54, height: 54, borderRadius: 18, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 24 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1.7, marginBottom: 10 },
  title: { color: theme.colors.text, fontSize: 30, fontWeight: '800', letterSpacing: -0.8 },
  subtitle: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21, marginTop: 10, maxWidth: 340 },
  form: { marginTop: 26 },
  label: { color: theme.colors.text, fontSize: 13, fontWeight: '700', marginBottom: 8 },
  secondLabel: { marginTop: 16 },
  input: { minHeight: 52, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.small, paddingHorizontal: 15, color: theme.colors.text, fontSize: 15 },
  error: { color: theme.colors.danger, marginTop: 14, lineHeight: 20 },
  loginLink: { minHeight: 46, alignItems: 'center', justifyContent: 'center', marginTop: 5 },
  loginText: { color: theme.colors.primary, fontSize: 14, fontWeight: '700' },
});
