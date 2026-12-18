import { router } from 'expo-router';
import { useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
import { useFeedback } from '@/components/Feedback';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import { api } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { setPendingEmail } from '@/services/pendingEmail';
import { theme } from '@/theme';

const MIN_LENGTH = 12;
const EMAIL_SHAPE = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;

function Requirement({ met, text }: { met: boolean; text: string }) {
  return (
    <View style={styles.requirement} accessibilityLabel={`${text}: ${met ? 'cumplido' : 'pendiente'}`}>
      <Ionicons name={met ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={met ? theme.colors.success : theme.colors.textMuted} />
      <Text style={[styles.requirementText, met && styles.requirementMet]}>{text}</Text>
    </View>
  );
}

export default function RegisterScreen() {
  const { notify } = useFeedback();
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const emailRef = useRef<FieldHandle>(null);
  const phoneRef = useRef<FieldHandle>(null);
  const passwordRef = useRef<FieldHandle>(null);
  const confirmationRef = useRef<FieldHandle>(null);

  const longEnough = password.length >= MIN_LENGTH;
  const matches = Boolean(confirmation) && password === confirmation;
  const emailLooksValid = EMAIL_SHAPE.test(email.trim());
  const ready = Boolean(username.trim()) && emailLooksValid && longEnough && matches;

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      const cleanEmail = email.trim().toLowerCase();
      await api.register({ username: username.trim(), email: cleanEmail, password, phone: phone.trim() || undefined });
      notify('success', 'Revisa tu correo', 'Te enviamos un código para activar tu cuenta.');
      setPendingEmail(cleanEmail);
      router.replace({ pathname: '/verify', params: { sent: '1' } });
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos crear tu cuenta. Inténtalo de nuevo.'));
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
            <Text style={styles.title}>Crea tu cuenta</Text>
            <Text style={styles.subtitle}>Es tu espacio privado. Solo tú verás las bases que conectes y sus copias. Te enviaremos un código a tu correo para activarla.</Text>

            <View style={styles.form}>
              <Field
                label="Nombre de usuario"
                icon="person-outline"
                value={username}
                onChangeText={setUsername}
                placeholder="Por ejemplo, aegis"
                textContentType="username"
                autoComplete="username-new"
                returnKeyType="next"
                onSubmitEditing={() => emailRef.current?.focus()}
                hint="Entre 3 y 32 caracteres: letras, números, punto o guion."
                maxLength={32}
              />
              <Field
                ref={emailRef}
                label="Correo"
                icon="mail-outline"
                value={email}
                onChangeText={setEmail}
                placeholder="aegis@ejemplo.com"
                keyboardType="email-address"
                textContentType="emailAddress"
                autoComplete="email"
                returnKeyType="next"
                onSubmitEditing={() => phoneRef.current?.focus()}
                error={email.trim() && !emailLooksValid ? 'Revisa el correo: debe parecerse a aegis@ejemplo.com.' : undefined}
                hint="Aquí te llegará el código para activar tu cuenta."
              />
              <Field
                ref={phoneRef}
                label="Celular"
                optional
                icon="call-outline"
                value={phone}
                onChangeText={setPhone}
                placeholder="+593 99 123 4567"
                keyboardType="phone-pad"
                textContentType="telephoneNumber"
                autoComplete="tel"
                maxLength={20}
                returnKeyType="next"
                onSubmitEditing={() => passwordRef.current?.focus()}
              />
              <Field
                ref={passwordRef}
                label="Contraseña"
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
                label="Repite la contraseña"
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
              {!!error && <View style={styles.error}><Notice tone="danger" title="No pudimos crear tu cuenta" message={error} /></View>}
              <AppButton title="Crear mi cuenta" loadingTitle="Creando tu cuenta…" icon="sparkles-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
            </View>

            <Pressable accessibilityRole="link" onPress={() => router.replace('/login')} style={styles.switchLink}>
              <Text style={styles.switchPrompt}>¿Ya tienes cuenta?</Text>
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
  form: { marginTop: 24, padding: 20, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  requirements: { gap: 8, marginTop: -2, marginBottom: 20 },
  requirement: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  requirementText: { color: theme.colors.textMuted, fontSize: 13 },
  requirementMet: { color: theme.colors.success },
  error: { marginBottom: 16 },
  switchLink: { minHeight: 48, flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center', justifyContent: 'center', marginTop: 12 },
  switchPrompt: { color: theme.colors.textSecondary, fontSize: 14 },
  switchText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
