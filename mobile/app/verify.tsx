import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import CodeBoxes, { CodeBoxesHandle } from '@/components/CodeBoxes';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const CODE_LENGTH = 6;
const RESEND_WAIT_SECONDS = 60;

export default function VerifyEmailScreen() {
  const { server } = useSession();
  const params = useLocalSearchParams<{ sent?: string }>();
  const { notify } = useFeedback();
  const [knownEmail] = useState(getPendingEmail);
  const [email, setEmail] = useState(knownEmail);
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const codeRef = useRef<CodeBoxesHandle>(null);
  // Si llegamos justo después de registrarse, el primer código acaba de salir.
  const [wait, setWait] = useState(params.sent === '1' ? RESEND_WAIT_SECONDS : 0);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const ready = Boolean(email.trim()) && code.length === CODE_LENGTH;

  async function submit(value = code) {
    if (!email.trim() || value.length !== CODE_LENGTH || loading) return;
    setError('');
    setInfo('');
    setLoading(true);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, () => api.verifyEmail(email.trim(), value));
      notify('success', 'Tu correo está confirmado', 'Ya puedes entrar con tu correo.');
      setPendingEmail(email);
      router.replace({ pathname: '/login', params: { verified: '1' } });
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos confirmar el código. Inténtalo de nuevo.'));
      setCode('');
      setTimeout(() => codeRef.current?.focus(), 100);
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
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      const response = await withVerifiedServer(server, () => api.resendCode(email.trim()));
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
      <Notice tone="info" icon="link-outline" title="Elige tu instancia de Aegis" message="Conecta el servidor donde iniciaste el registro para validar tu correo." />
      <AppButton title="Conectar servidor" icon="arrow-forward" onPress={() => router.push('/connect-server')} />
    </AuthSheet>;
  }

  return (
    <AuthSheet
      back
      title="Revisa tu correo"
      subtitle={knownEmail
        ? <>Código enviado a <Text style={styles.email}>{email}</Text></>
        : `Escribe tu correo y el código de ${CODE_LENGTH} números que te enviamos.`}
      footer={
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ disabled: wait > 0 || resending || !email.trim() }}
          onPress={() => void resend()}
          style={styles.link}
        >
          <Text style={[styles.linkText, wait > 0 && styles.waiting]}>
            {resending ? 'Enviando…' : wait > 0 ? `Otro código en ${wait} s` : 'Envíame otro código'}
          </Text>
        </Pressable>
      }
    >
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
        />
      )}
      <CodeBoxes
        ref={codeRef}
        value={code}
        onChange={(value) => { setCode(value); setError(''); }}
        onComplete={(value) => void submit(value)}
        autoFocus={Boolean(knownEmail)}
        error={error}
      />
      {!!info && <Text style={styles.info}>{info}</Text>}
      <AppButton title="Confirmar" loadingTitle="Confirmando…" icon="checkmark-circle-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  email: { color: theme.colors.text, fontWeight: '700' },
  info: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18, marginTop: -8, marginBottom: 16 },
  link: { minHeight: 44, justifyContent: 'center', marginTop: 6 },
  linkText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
  waiting: { color: theme.colors.textMuted, fontWeight: '400' },
});
