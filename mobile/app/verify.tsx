import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import Notice from '@/components/Notice';
import { api } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { theme } from '@/theme';

const CODE_LENGTH = 6;
const RESEND_WAIT_SECONDS = 60;

export default function VerifyEmailScreen() {
  const params = useLocalSearchParams<{ email?: string; sent?: string }>();
  const { notify } = useFeedback();
  const [email, setEmail] = useState(typeof params.email === 'string' ? params.email : '');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  // Si llegamos justo después de registrarse, el primer código acaba de salir.
  const [wait, setWait] = useState(params.sent === '1' ? RESEND_WAIT_SECONDS : 0);
  const knownEmail = typeof params.email === 'string' && params.email.length > 0;

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const ready = Boolean(email.trim()) && code.length === CODE_LENGTH;

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setInfo('');
    setLoading(true);
    try {
      await api.verifyEmail(email.trim(), code);
      notify('success', 'Tu correo está confirmado', 'Ya puedes entrar con tu usuario o tu correo.');
      router.replace({ pathname: '/login', params: { identifier: email.trim(), verified: '1' } });
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos confirmar el código. Inténtalo de nuevo.'));
    } finally {
      setLoading(false);
    }
  }

  async function resend() {
    if (!email.trim() || wait > 0 || resending) return;
    setError('');
    setInfo('');
    setResending(true);
    try {
      const response = await api.resendCode(email.trim());
      setInfo(`${response.detail} Puede tardar unos minutos; revisa también la carpeta de correo no deseado.`);
      setCode('');
      setWait(RESEND_WAIT_SECONDS);
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos enviar otro código. Inténtalo de nuevo.'));
    } finally {
      setResending(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.screen} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.column}>
            <BrandMark size={64} glow />
            <Text style={styles.title}>Revisa tu correo</Text>
            <Text style={styles.subtitle}>
              {knownEmail
                ? <>Te enviamos un código de {CODE_LENGTH} números a <Text style={styles.email}>{email}</Text>. Escríbelo aquí para activar tu cuenta.</>
                : `Escribe tu correo y el código de ${CODE_LENGTH} números que te enviamos.`}
            </Text>

            <View style={styles.form}>
              {!knownEmail && (
                <Field
                  label="Correo"
                  icon="mail-outline"
                  value={email}
                  onChangeText={setEmail}
                  placeholder="ana@ejemplo.com"
                  keyboardType="email-address"
                  textContentType="emailAddress"
                  autoComplete="email"
                />
              )}
              <Field
                label="Código"
                icon="keypad-outline"
                value={code}
                onChangeText={(text) => { setCode(text.replace(/[^0-9]/g, '').slice(0, CODE_LENGTH)); setError(''); }}
                placeholder="123456"
                keyboardType="number-pad"
                maxLength={CODE_LENGTH}
                textContentType="oneTimeCode"
                autoComplete="one-time-code"
                autoFocus={knownEmail}
                returnKeyType="go"
                onSubmitEditing={() => void submit()}
                hint="El código vence en unos minutos y solo sirve una vez."
              />
              {!!info && <View style={styles.notice}><Notice tone="info" icon="mail-unread-outline" title="Código enviado" message={info} /></View>}
              {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos confirmar tu correo" message={error} /></View>}
              <AppButton title="Confirmar mi correo" loadingTitle="Confirmando…" icon="checkmark-circle-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
            </View>

            <Pressable
              accessibilityRole="button"
              accessibilityState={{ disabled: wait > 0 || resending || !email.trim() }}
              onPress={() => void resend()}
              style={styles.resend}
            >
              <Ionicons name="refresh" size={15} color={wait > 0 ? theme.colors.textMuted : theme.colors.secondary} />
              <Text style={[styles.resendText, wait > 0 && styles.resendWaiting]}>
                {resending ? 'Enviando…' : wait > 0 ? `Pide otro código en ${wait} s` : '¿No te llegó? Envíame otro código'}
              </Text>
            </Pressable>
            <Pressable accessibilityRole="link" onPress={() => router.replace('/login')} style={styles.switchLink}>
              <Text style={styles.switchPrompt}>¿Ya confirmaste tu correo?</Text>
              <Text style={styles.switchText}>Entra aquí</Text>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  screen: { flexGrow: 1, justifyContent: 'center', paddingHorizontal: 22, paddingTop: 40, paddingBottom: 28 },
  column: { width: '100%', maxWidth: 440, alignSelf: 'center' },
  title: { color: theme.colors.text, ...theme.type.display, marginTop: 20 },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 8 },
  email: { color: theme.colors.text, fontWeight: '700' },
  form: { marginTop: 24, padding: 20, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  notice: { marginBottom: 16 },
  resend: { minHeight: 48, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 12 },
  resendText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  resendWaiting: { color: theme.colors.textMuted, fontWeight: '400' },
  switchLink: { minHeight: 44, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center', justifyContent: 'center' },
  switchPrompt: { color: theme.colors.textSecondary, fontSize: 14 },
  switchText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
