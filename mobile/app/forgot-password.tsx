import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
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
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.screen} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.column}>
            <BrandMark size={64} glow />
            <Text style={styles.title}>¿Olvidaste tu contraseña?</Text>
            <Text style={styles.subtitle}>Escribe el correo de tu cuenta y te enviaremos un código para elegir una contraseña nueva.</Text>

            <View style={styles.form}>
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
              <AppButton title="Enviarme un código" loadingTitle="Enviando…" icon="mail-outline" loading={loading} disabled={!emailLooksValid} onPress={() => void submit()} />
            </View>

            <Pressable accessibilityRole="link" onPress={() => router.push('/reset-password')} style={styles.switchLink}>
              <Text style={styles.switchPrompt}>¿Ya tienes un código?</Text>
              <Text style={styles.switchText}>Escríbelo aquí</Text>
            </Pressable>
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
  title: { color: theme.colors.text, ...theme.type.display, marginTop: 20 },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 8 },
  form: { marginTop: 24, padding: 20, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  notice: { marginBottom: 16 },
  switchLink: { minHeight: 44, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 8 },
  switchPrompt: { color: theme.colors.textSecondary, fontSize: 14 },
  switchText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
