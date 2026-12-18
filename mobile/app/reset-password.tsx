import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { theme } from '@/theme';

const CODE_LENGTH = 6;
const MIN_LENGTH = 12;
const RESEND_WAIT_SECONDS = 60;
const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function Requirement({ met, text }: { met: boolean; text: string }) {
  return (
    <View style={styles.requirement} accessibilityLabel={`${text}: ${met ? 'cumplido' : 'pendiente'}`}>
      <Ionicons name={met ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={met ? theme.colors.success : theme.colors.textMuted} />
      <Text style={[styles.requirementText, met && styles.requirementMet]}>{text}</Text>
    </View>
  );
}

type Step = 'code' | 'password';

export default function ResetPasswordScreen() {
  const params = useLocalSearchParams<{ sent?: string }>();
  // Paso 1: el código (lo comprueba el servidor). Paso 2: la contraseña nueva.
  const [step, setStep] = useState<Step>('code');
  const [checking, setChecking] = useState(false);
  const codeRef = useRef<FieldHandle>(null);
  const [knownEmail] = useState(getPendingEmail);
  const [email, setEmail] = useState(knownEmail);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  // Si venimos de pedir el código, el primero acaba de salir.
  const [wait, setWait] = useState(params.sent === '1' ? RESEND_WAIT_SECONDS : 0);
  const passwordRef = useRef<FieldHandle>(null);
  const confirmationRef = useRef<FieldHandle>(null);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const emailLooksValid = EMAIL_SHAPE.test(email.trim());
  const longEnough = password.length >= MIN_LENGTH;
  const matches = Boolean(confirmation) && password === confirmation;
  const codeReady = emailLooksValid && code.length === CODE_LENGTH;
  const ready = codeReady && longEnough && matches;

  async function checkCode() {
    if (!codeReady || checking) return;
    setError('');
    setInfo('');
    setChecking(true);
    try {
      await api.verifyResetCode(email.trim(), code);
      setStep('password');
      setTimeout(() => passwordRef.current?.focus(), 150);
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos comprobar el código. Inténtalo de nuevo.'));
    } finally {
      setChecking(false);
    }
  }

  function backToCode(message = '') {
    setStep('code');
    setCode('');
    setPassword('');
    setConfirmation('');
    setError(message);
    setTimeout(() => codeRef.current?.focus(), 150);
  }

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setInfo('');
    setLoading(true);
    try {
      await api.resetPassword(email.trim(), code, password);
      setPendingEmail(email);
      router.replace({ pathname: '/login', params: { reset: '1' } });
    } catch (cause) {
      const message = friendlyError(cause, 'No pudimos cambiar tu contraseña. Inténtalo de nuevo.');
      // Si el código venció mientras elegía la contraseña, vuelve al paso 1.
      if (cause instanceof ApiError && cause.status === 400 && /código/i.test(cause.message)) backToCode(message);
      else setError(message);
    } finally {
      setLoading(false);
    }
  }

  async function resend() {
    if (!emailLooksValid || wait > 0 || resending) return;
    setError('');
    setInfo('');
    setResending(true);
    try {
      const response = await api.forgotPassword(email.trim());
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
            <Text style={styles.stepLabel}>Paso {step === 'code' ? 1 : 2} de 2</Text>
            <Text style={styles.title}>{step === 'code' ? 'Revisa tu correo' : 'Elige una contraseña nueva'}</Text>
            <Text style={styles.subtitle}>
              {step === 'password'
                ? `Escríbela dos veces. Al cambiarla cerraremos tus sesiones abiertas.`
                : knownEmail
                  ? <>Si hay una cuenta con <Text style={styles.email}>{email}</Text>, te enviamos un código de {CODE_LENGTH} números. Escríbelo aquí.</>
                  : `Escribe tu correo y el código de ${CODE_LENGTH} números que te enviamos.`}
            </Text>

            {step === 'code' ? (
              <View key="paso-codigo" style={styles.form}>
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
                    autoFocus
                  />
                )}
                <Field
                  ref={codeRef}
                  label="Código"
                  icon="keypad-outline"
                  value={code}
                  onChangeText={(text) => { setCode(text.replace(/[^0-9]/g, '').slice(0, CODE_LENGTH)); setError(''); }}
                  placeholder="123456"
                  keyboardType="number-pad"
                  maxLength={CODE_LENGTH}
                  textContentType="oneTimeCode"
                  autoComplete="one-time-code"
                  autoFocus={Boolean(knownEmail)}
                  returnKeyType="go"
                  onSubmitEditing={() => void checkCode()}
                  hint="El código vence en unos minutos y solo sirve una vez."
                />
                {!!info && <View style={styles.notice}><Notice tone="info" icon="mail-unread-outline" title="Código enviado" message={info} /></View>}
                {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos comprobar el código" message={error} /></View>}
                <AppButton title="Continuar" loadingTitle="Comprobando…" icon="arrow-forward" loading={checking} disabled={!codeReady} onPress={() => void checkCode()} />
              </View>
            ) : (
              <View key="paso-contrasena" style={styles.form}>
                <View style={styles.notice}><Notice tone="success" icon="checkmark-circle-outline" title="Código correcto" message="Ahora elige tu contraseña nueva." /></View>
                <Field
                  ref={passwordRef}
                  label="Contraseña nueva"
                  icon="lock-closed-outline"
                  value={password}
                  onChangeText={setPassword}
                  placeholder="Crea una contraseña"
                  secure
                  textContentType="newPassword"
                  autoComplete="password-new"
                  returnKeyType="next"
                  onSubmitEditing={() => confirmationRef.current?.focus()}
                />
                <Field
                  ref={confirmationRef}
                  label="Repite la contraseña nueva"
                  icon="lock-closed-outline"
                  value={confirmation}
                  onChangeText={setConfirmation}
                  placeholder="Escríbela otra vez"
                  secure
                  textContentType="newPassword"
                  returnKeyType="go"
                  onSubmitEditing={() => void submit()}
                />
                <View style={styles.requirements}>
                  <Requirement met={longEnough} text={`Al menos ${MIN_LENGTH} caracteres${password && !longEnough ? ` (llevas ${password.length})` : ''}`} />
                  <Requirement met={matches} text="Las dos contraseñas coinciden" />
                </View>
                {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos cambiar tu contraseña" message={error} /></View>}
                <AppButton title="Cambiar mi contraseña" loadingTitle="Cambiando…" icon="key-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
              </View>
            )}

            {step === 'code' ? (
              <Pressable
                accessibilityRole="button"
                accessibilityState={{ disabled: wait > 0 || resending || !emailLooksValid }}
                onPress={() => void resend()}
                style={styles.resend}
              >
                <Ionicons name="refresh" size={15} color={wait > 0 ? theme.colors.textMuted : theme.colors.secondary} />
                <Text style={[styles.resendText, wait > 0 && styles.resendWaiting]}>
                  {resending ? 'Enviando…' : wait > 0 ? `Pide otro código en ${wait} s` : '¿No te llegó? Envíame otro código'}
                </Text>
              </Pressable>
            ) : (
              <Pressable accessibilityRole="button" onPress={() => backToCode()} style={styles.resend}>
                <Ionicons name="arrow-back" size={15} color={theme.colors.secondary} />
                <Text style={styles.resendText}>Usar otro código</Text>
              </Pressable>
            )}
            <Pressable accessibilityRole="link" onPress={() => router.replace('/login')} style={styles.switchLink}>
              <Text style={styles.switchPrompt}>¿La recordaste?</Text>
              <Text style={styles.switchText}>Vuelve a entrar</Text>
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
  stepLabel: { color: theme.colors.secondary, fontSize: 13, fontWeight: '700', marginTop: 20 },
  title: { color: theme.colors.text, ...theme.type.display, marginTop: 6 },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 8 },
  email: { color: theme.colors.text, fontWeight: '700' },
  form: { marginTop: 24, padding: 20, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  requirements: { gap: 8, marginTop: -2, marginBottom: 20 },
  requirement: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  requirementText: { color: theme.colors.textMuted, fontSize: 13 },
  requirementMet: { color: theme.colors.success },
  notice: { marginBottom: 16 },
  resend: { minHeight: 48, flexDirection: 'row', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 12 },
  resendText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  resendWaiting: { color: theme.colors.textMuted, fontWeight: '400' },
  switchLink: { minHeight: 44, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center', justifyContent: 'center' },
  switchPrompt: { color: theme.colors.textSecondary, fontSize: 14 },
  switchText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
