import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import CodeBoxes, { CodeBoxesHandle } from '@/components/CodeBoxes';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import PasswordRequirements from '@/components/PasswordRequirements';
import { ApiError, api, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { passwordIsStrong } from '@/services/passwordRules';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const CODE_LENGTH = 6;
const RESEND_WAIT_SECONDS = 60;
const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Step = 'code' | 'password';

export default function ResetPasswordScreen() {
  const { server } = useSession();
  const params = useLocalSearchParams<{ sent?: string }>();
  // Paso 1: el código (lo comprueba el servidor). Paso 2: la contraseña nueva.
  const [step, setStep] = useState<Step>('code');
  const [checking, setChecking] = useState(false);
  const codeRef = useRef<CodeBoxesHandle>(null);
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
  const strong = passwordIsStrong(password);
  const matches = Boolean(confirmation) && password === confirmation;
  const codeReady = emailLooksValid && code.length === CODE_LENGTH;
  const ready = codeReady && strong && matches;

  async function checkCode(value = code) {
    if (!emailLooksValid || value.length !== CODE_LENGTH || checking) return;
    setError('');
    setInfo('');
    setChecking(true);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, () => api.verifyResetCode(email.trim(), value));
      setStep('password');
      setTimeout(() => passwordRef.current?.focus(), 150);
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos comprobar el código. Inténtalo de nuevo.'));
      setCode('');
      setTimeout(() => codeRef.current?.focus(), 100);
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
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, () => api.resetPassword(email.trim(), code, password));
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
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      const response = await withVerifiedServer(server, () => api.forgotPassword(email.trim()));
      setInfo(`${response.detail} Revisa también la carpeta de correo no deseado.`);
      setCode('');
      setWait(RESEND_WAIT_SECONDS);
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos enviar otro código. Inténtalo de nuevo.'));
    } finally {
      setResending(false);
    }
  }

  if (!server) {
    return <AuthSheet back backdropBack compact title="Conecta tu servidor">
      <Notice tone="info" icon="link-outline" title="Elige tu instancia de Aegis" message="Conecta el servidor donde pediste el código para continuar." />
      <AppButton title="Conectar servidor" icon="arrow-forward" onPress={() => router.push('/connect-server')} />
    </AuthSheet>;
  }

  const onCodeStep = step === 'code';
  return (
    <AuthSheet
      back
      eyebrow={`Paso ${onCodeStep ? 1 : 2} de 2`}
      title={onCodeStep ? 'Revisa tu correo' : 'Contraseña nueva'}
      subtitle={onCodeStep
        ? knownEmail
          ? <>Si hay una cuenta con <Text style={styles.email}>{email}</Text>, te enviamos un código.</>
          : `Escribe tu correo y el código de ${CODE_LENGTH} números que te enviamos.`
        : 'Al cambiarla cerraremos tus sesiones abiertas.'}
      footer={onCodeStep ? (
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ disabled: wait > 0 || resending || !emailLooksValid }}
          onPress={() => void resend()}
          style={styles.link}
        >
          <Text style={[styles.linkText, wait > 0 && styles.waiting]}>
            {resending ? 'Enviando…' : wait > 0 ? `Otro código en ${wait} s` : 'Envíame otro código'}
          </Text>
        </Pressable>
      ) : (
        <Pressable accessibilityRole="button" onPress={() => backToCode()} style={styles.link}>
          <Text style={styles.linkText}>Usar otro código</Text>
        </Pressable>
      )}
    >
      {onCodeStep ? (
        <View key="paso-codigo">
          {!knownEmail && (
            <Field
              label="Correo"
              icon="mail-outline"
              value={email}
              onChangeText={setEmail}
              placeholder="aegis@ejemplo.com"
              keyboardType="email-address"
              textContentType="emailAddress"
              autoComplete="email"
              autoFocus
            />
          )}
          <CodeBoxes
            ref={codeRef}
            value={code}
            onChange={(value) => { setCode(value); setError(''); }}
            onComplete={(value) => void checkCode(value)}
            autoFocus={Boolean(knownEmail)}
            error={error}
          />
          {!!info && <Text style={styles.info}>{info}</Text>}
          <AppButton title="Continuar" loadingTitle="Comprobando…" icon="arrow-forward" loading={checking} disabled={!codeReady} onPress={() => void checkCode()} />
        </View>
      ) : (
        <View key="paso-contrasena">
          <View style={styles.ok}>
            <Ionicons name="checkmark-circle" size={16} color={theme.colors.success} />
            <Text style={styles.okText}>Código correcto</Text>
          </View>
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
            label="Repítela"
            icon="lock-closed-outline"
            value={confirmation}
            onChangeText={setConfirmation}
            placeholder="Escríbela otra vez"
            secure
            textContentType="newPassword"
            returnKeyType="go"
            onSubmitEditing={() => void submit()}
          />
          <PasswordRequirements password={password} confirmation={confirmation} />
          {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos cambiar tu contraseña" message={error} /></View>}
          <AppButton title="Cambiar contraseña" loadingTitle="Cambiando…" icon="key-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
        </View>
      )}
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  email: { color: theme.colors.text, fontWeight: '700' },
  ok: { flexDirection: 'row', alignItems: 'center', gap: 6, marginBottom: 14 },
  okText: { color: theme.colors.success, fontSize: 14, fontWeight: '700' },
  info: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18, marginTop: -8, marginBottom: 16 },
  notice: { marginBottom: 16 },
  link: { minHeight: 44, justifyContent: 'center', marginTop: 6 },
  linkText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  waiting: { color: theme.colors.textMuted, fontWeight: '400' },
});
