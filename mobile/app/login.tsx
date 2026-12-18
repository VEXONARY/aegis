import { router, useLocalSearchParams } from 'expo-router';
import { useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import AppButton from '@/components/AppButton';
import { BrandLockup } from '@/components/Brand';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { clearPendingEmail, getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function LoginScreen() {
  const { signIn } = useSession();
  const params = useLocalSearchParams<{ verified?: string; reset?: string }>();
  const justVerified = params.verified === '1';
  const justReset = params.reset === '1';
  const [email, setEmail] = useState(() => (justVerified || justReset ? getPendingEmail() : ''));
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeRequired, setCodeRequired] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const passwordRef = useRef<FieldHandle>(null);
  const codeRef = useRef<FieldHandle>(null);

  const emailLooksValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const ready = Boolean(emailLooksValid && password && (!codeRequired || code.trim().length >= 6));

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      await signIn(await api.login(email.trim(), password, code.trim()));
      clearPendingEmail();
      router.replace('/(tabs)');
    } catch (cause) {
      if (cause instanceof ApiError && cause.emailVerificationRequired) {
        setPendingEmail(cause.email);
        router.push('/verify');
      } else if (cause instanceof ApiError && cause.totpRequired && !codeRequired) {
        setCodeRequired(true);
        setTimeout(() => codeRef.current?.focus(), 150);
      } else {
        setError(friendlyError(cause, 'No pudimos iniciar tu sesión. Inténtalo de nuevo.'));
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.screen} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.column}>
            <View style={styles.brand}><BrandLockup size={112} /></View>
            <Text style={styles.title}>Hola de nuevo</Text>
            <Text style={styles.subtitle}>Entra para ver tus bases y sus copias de seguridad.</Text>

            <View style={styles.form}>
              {justReset && <View style={styles.error}><Notice tone="success" icon="checkmark-circle-outline" title="Tu contraseña se cambió" message="Entra con tu contraseña nueva. Cerramos tus otras sesiones por seguridad." /></View>}
              {justVerified && <View style={styles.error}><Notice tone="success" icon="checkmark-circle-outline" title="Tu correo está confirmado" message="Escribe tu contraseña para entrar." /></View>}
              <Field
                label="Correo"
                icon="mail-outline"
                value={email}
                onChangeText={setEmail}
                placeholder="ana@ejemplo.com"
                keyboardType="email-address"
                textContentType="emailAddress"
                autoComplete="email"
                returnKeyType="next"
                onSubmitEditing={() => passwordRef.current?.focus()}
                autoFocus={!email}
              />
              <Field
                ref={passwordRef}
                autoFocus={justVerified || justReset}
                label="Contraseña"
                icon="lock-closed-outline"
                value={password}
                onChangeText={setPassword}
                placeholder="Tu contraseña"
                secure
                textContentType="password"
                autoComplete="password"
                returnKeyType="go"
                onSubmitEditing={() => void submit()}
              />
              {codeRequired && (
                <>
                  <Notice tone="info" icon="phone-portrait-outline" title="Falta un paso" message="Tu cuenta usa verificación en dos pasos. Abre tu app de autenticación y escribe el código que aparece." />
                  <View style={styles.gap} />
                  <Field
                    ref={codeRef}
                    label="Código de verificación"
                    icon="keypad-outline"
                    value={code}
                    onChangeText={(text) => setCode(text.replace(/[^0-9]/g, ''))}
                    placeholder="123456"
                    keyboardType="number-pad"
                    maxLength={8}
                    textContentType="oneTimeCode"
                    autoComplete="one-time-code"
                    returnKeyType="go"
                    onSubmitEditing={() => void submit()}
                  />
                </>
              )}
              {!!error && <View style={styles.error}><Notice tone="danger" title="No pudimos iniciar tu sesión" message={error} /></View>}
              <Pressable accessibilityRole="link" onPress={() => { if (email.trim()) setPendingEmail(email); router.push('/forgot-password'); }} style={styles.forgot}>
                <Text style={styles.forgotText}>¿Olvidaste tu contraseña?</Text>
              </Pressable>
              <AppButton title="Entrar" loadingTitle="Entrando…" icon="log-in-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
            </View>

            <Pressable accessibilityRole="link" onPress={() => router.push('/register')} style={styles.switchLink}>
              <Text style={styles.switchPrompt}>¿Es tu primera vez?</Text>
              <Text style={styles.switchText}>Crea una cuenta</Text>
            </Pressable>
            <View style={styles.footer}>
              <Ionicons name="lock-closed" size={13} color={theme.colors.textMuted} />
              <Text style={styles.footerText}>Tu información viaja cifrada</Text>
            </View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  screen: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 22, paddingVertical: 28 },
  column: { width: '100%', maxWidth: 440, alignSelf: 'center' },
  brand: { alignItems: 'center', marginBottom: 30 },
  title: { color: theme.colors.text, ...theme.type.display, textAlign: 'center' },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.body, textAlign: 'center', marginTop: 8 },
  form: { marginTop: 28, padding: 20, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  gap: { height: 14 },
  forgot: { minHeight: 40, alignSelf: 'flex-end', justifyContent: 'center', marginTop: -6, marginBottom: 10 },
  forgotText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  error: { marginBottom: 16 },
  switchLink: { minHeight: 48, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 12 },
  switchPrompt: { color: theme.colors.textSecondary, fontSize: 14 },
  switchText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  footer: { flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 10 },
  footerText: { color: theme.colors.textMuted, fontSize: 12 },
});
