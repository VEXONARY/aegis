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
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const MIN_LENGTH = 12;

function Requirement({ met, text }: { met: boolean; text: string }) {
  return (
    <View style={styles.requirement} accessibilityLabel={`${text}: ${met ? 'cumplido' : 'pendiente'}`}>
      <Ionicons name={met ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={met ? theme.colors.success : theme.colors.textMuted} />
      <Text style={[styles.requirementText, met && styles.requirementMet]}>{text}</Text>
    </View>
  );
}

export default function RegisterScreen() {
  const { signIn } = useSession();
  const { notify } = useFeedback();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const passwordRef = useRef<FieldHandle>(null);
  const confirmationRef = useRef<FieldHandle>(null);

  const longEnough = password.length >= MIN_LENGTH;
  const matches = Boolean(confirmation) && password === confirmation;
  const ready = Boolean(username.trim()) && longEnough && matches;

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      await signIn(await api.register(username.trim(), password));
      notify('success', 'Tu cuenta está lista', 'Ahora conecta tu primera base para empezar a protegerla.');
      router.replace('/(tabs)');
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
            <Text style={styles.subtitle}>Es tu espacio privado. Solo tú verás las bases que conectes y sus copias.</Text>

            <View style={styles.form}>
              <Field
                label="Nombre de usuario"
                icon="person-outline"
                value={username}
                onChangeText={setUsername}
                placeholder="Por ejemplo, ana.ruiz"
                textContentType="username"
                autoComplete="username-new"
                returnKeyType="next"
                onSubmitEditing={() => passwordRef.current?.focus()}
                hint="Lo usarás para entrar."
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
