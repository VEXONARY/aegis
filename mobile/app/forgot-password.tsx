import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import Field from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordScreen() {
  const { server } = useSession();
  const [email, setEmail] = useState(getPendingEmail);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const emailLooksValid = EMAIL_SHAPE.test(email.trim());

  async function submit() {
    if (!emailLooksValid || loading) return;
    setError('');
    setLoading(true);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, () => api.forgotPassword(email.trim()));
      setPendingEmail(email);
      router.push({ pathname: '/reset-password', params: { sent: '1' } });
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos enviar el código. Inténtalo de nuevo.'));
    } finally {
      setLoading(false);
    }
  }

  if (!server) {
    return <AuthSheet back backdropBack compact title="Conecta tu servidor">
      <Notice tone="info" icon="link-outline" title="Elige tu instancia de Aegis" message="Conecta el servidor asociado a tu cuenta para recuperar la contraseña." />
      <AppButton title="Conectar servidor" icon="arrow-forward" onPress={() => router.push('/connect-server')} />
    </AuthSheet>;
  }

  return (
    <AuthSheet
      back
      title="¿Olvidaste tu contraseña?"
      subtitle="Te enviaremos un código a tu correo."
    >
      <Field
        label="Correo"
        icon="mail-outline"
        value={email}
        onChangeText={(text) => { setEmail(text); setError(''); }}
        placeholder="aegis@ejemplo.com"
        keyboardType="email-address"
        textContentType="emailAddress"
        autoComplete="email"
        autoFocus={!email}
        returnKeyType="send"
        onSubmitEditing={() => void submit()}
        error={email.trim() && !emailLooksValid ? 'Revisa el correo: debe parecerse a aegis@ejemplo.com.' : undefined}
      />
      {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos enviar el código" message={error} /></View>}
      <AppButton title="Enviar código" loadingTitle="Enviando…" icon="mail-outline" loading={loading} disabled={!emailLooksValid} onPress={() => void submit()} />
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  notice: { marginBottom: 16 },
});
