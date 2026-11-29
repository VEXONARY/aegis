import { useState } from 'react';
import { router } from 'expo-router';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import { ApiError, api } from '@/services/api';
import { useSession } from '@/services/session';
import AppButton from '@/components/AppButton';
import AuthField from '@/components/AuthField';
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
      <KeyboardAvoidingView style={styles.keyboard} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.screen} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.brandMark}><Ionicons name="shield-checkmark" size={25} color={theme.colors.primary} /></View>
          <Text style={styles.eyebrow}>AEGIS · TUS COPIAS, BAJO CONTROL</Text>
          <Text style={styles.title}>Hola de nuevo</Text>
          <Text style={styles.subtitle}>Inicia sesión para encontrar tus bases y copias en un solo lugar.</Text>
          <View style={styles.form}>
            <AuthField label="Usuario" value={username} onChangeText={setUsername} placeholder="Tu nombre de usuario" icon="person-outline" textContentType="username" autoCapitalize="none" />
            <View style={styles.fieldGap} />
            <AuthField label="Contraseña" value={password} onChangeText={setPassword} placeholder="Tu contraseña" icon="lock-closed-outline" secure textContentType="password" autoCapitalize="none" />
            {totpRequired && <View style={styles.additionalField}>
              <AuthField label="Código de verificación" value={code} onChangeText={setCode} placeholder="Código de 6 u 8 dígitos" icon="shield-checkmark-outline" keyboardType="number-pad" maxLength={8} textContentType="oneTimeCode" autoCapitalize="none" />
            </View>}
          {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
          <View style={styles.submitButton}><AppButton title="Iniciar sesión" icon="arrow-forward" loading={loading} disabled={!username || !password || (totpRequired && !code)} onPress={() => void submit()} /></View>
          <Pressable accessibilityRole="button" onPress={() => router.push('/register')} style={styles.registerLink}>
            <Text style={styles.registerPrompt}>¿Aún no tienes cuenta?</Text><Text style={styles.registerText}>Crear una cuenta</Text>
          </Pressable>
        </View>
          <View style={styles.footer}><Ionicons name="lock-closed-outline" size={14} color={theme.colors.success} /><Text style={styles.footerText}>Tus datos se transmiten de forma segura</Text></View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  keyboard: { flex: 1 },
  screen: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 24, paddingVertical: 26 },
  brandMark: { width: 50, height: 50, borderRadius: 16, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 20 },
  eyebrow: { color: theme.colors.primary, fontSize: 10, fontWeight: '800', letterSpacing: 1.1, marginBottom: 9 },
  title: { color: theme.colors.text, fontSize: 32, lineHeight: 38, fontWeight: '800', letterSpacing: -0.7 },
  subtitle: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21, marginTop: 8, maxWidth: 340 },
  form: { marginTop: 23, padding: 17, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, ...theme.shadow.card },
  fieldGap: { height: 16 },
  additionalField: { marginTop: 16 },
  submitButton: { marginTop: 19 },
  error: { color: theme.colors.danger, marginTop: 14, lineHeight: 20 },
  registerLink: { minHeight: 48, flexDirection: 'row', gap: 5, alignItems: 'center', justifyContent: 'center', marginTop: 7 },
  registerPrompt: { color: theme.colors.textSecondary, fontSize: 13 },
  registerText: { color: theme.colors.primary, fontSize: 13, fontWeight: '700' },
  footer: { flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 18 },
  footerText: { color: theme.colors.textMuted, fontSize: 12 },
});
