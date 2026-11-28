import { useState } from 'react';
import { router } from 'expo-router';
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ApiError, api } from '@/services/api';
import { useSession } from '@/services/session';
import AppButton from '@/components/AppButton';
import { theme } from '@/theme';

export default function LoginScreen() {
  const { signIn } = useSession();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [totpRequired, setTotpRequired] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit() {
    setError('');
    setLoading(true);
    try {
      await signIn(await api.login(username.trim(), password, code.trim()));
      router.replace('/(tabs)');
    } catch (cause) {
      if (cause instanceof ApiError) {
        if (cause.totpRequired) setTotpRequired(true);
        setError(cause.message);
      } else setError('Ocurrió un error inesperado. Inténtalo de nuevo.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={styles.brandMark}><Ionicons name="shield-checkmark" size={26} color={theme.colors.primary} /></View>
        <Text style={styles.eyebrow}>AEGIS</Text>
        <Text style={styles.title}>{'Hola de nuevo'}</Text>
        <Text style={styles.subtitle}>Entra para cuidar tus copias y estar tranquilo.</Text>
        <View style={styles.form}>
          <Text style={styles.label}>Usuario</Text>
          <TextInput value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} textContentType="username" placeholder="Tu usuario" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Usuario" />
          <Text style={[styles.label, styles.secondLabel]}>Contraseña</Text>
          <TextInput value={password} onChangeText={setPassword} secureTextEntry textContentType="password" placeholder="Tu contraseña" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Contraseña" />
          {totpRequired && <>
            <Text style={[styles.label, styles.secondLabel]}>Código de verificación</Text>
            <TextInput value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={8} placeholder="000000" placeholderTextColor="#94a3b8" style={styles.input} accessibilityLabel="Código de verificación" />
          </>}
          {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
          <AppButton title="Entrar" icon="arrow-forward" loading={loading} disabled={!username || !password} onPress={() => void submit()} />
          <Pressable accessibilityRole="button" onPress={() => router.push('/register')} style={styles.registerLink}>
            <Text style={styles.registerText}>¿Primera vez? Crea tu cuenta</Text>
          </Pressable>
        </View>
        <Text style={styles.footer}>Tu conexión está protegida</Text>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  screen: { flex: 1, justifyContent: 'center', paddingHorizontal: 28, paddingVertical: 28 },
  brandMark: { width: 54, height: 54, borderRadius: 18, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 24 },
  eyebrow: { color: theme.colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1.7, marginBottom: 10 },
  title: { color: theme.colors.text, fontSize: 34, lineHeight: 40, fontWeight: '800', letterSpacing: -0.8 },
  subtitle: { color: theme.colors.textSecondary, fontSize: 15, lineHeight: 24, marginTop: 12, maxWidth: 340 },
  form: { marginTop: 28 },
  label: { color: theme.colors.text, fontSize: 13, fontWeight: '700', marginBottom: 8 },
  secondLabel: { marginTop: 18 },
  input: { minHeight: 52, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.small, paddingHorizontal: 15, color: theme.colors.text, fontSize: 16 },
  error: { color: theme.colors.danger, marginTop: 14, lineHeight: 20 },
  registerLink: { minHeight: 48, alignItems: 'center', justifyContent: 'center', marginTop: 10 },
  registerText: { color: theme.colors.primary, fontSize: 14, fontWeight: '700' },
  footer: { color: theme.colors.textMuted, fontSize: 12, textAlign: 'center', marginTop: 28 },
});
