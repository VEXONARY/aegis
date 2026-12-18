import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import Field from '@/components/Field';
import Notice from '@/components/Notice';
import { api } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { theme } from '@/theme';

const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordScreen() {
  const [email, setEmail] = useState(getPendingEmail);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const emailLooksValid = EMAIL_SHAPE.test(email.trim());

  async function submit() {
    if (!emailLooksValid || loading) return;
    setError('');
    setLoading(true);
    try {
      await api.forgotPassword(email.trim());
      setPendingEmail(email);
      router.push({ pathname: '/reset-password', params: { sent: '1' } });
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos enviar el código. Inténtalo de nuevo.'));
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthSheet
      back
      title="¿Olvidaste tu contraseña?"
      subtitle="Te enviaremos un código a tu correo."
      footer={
        <Pressable accessibilityRole="link" onPress={() => router.push('/reset-password')} style={styles.link}>
          <Text style={styles.linkText}>Ya tengo un código</Text>
        </Pressable>
      }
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
  link: { minHeight: 44, justifyContent: 'center', marginTop: 6 },
  linkText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
