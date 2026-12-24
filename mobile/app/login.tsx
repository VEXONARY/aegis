import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { clearPendingEmail, getPendingEmail, setPendingEmail } from '@/services/pendingEmail';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function LoginScreen() {
  const { signIn, server } = useSession();
  const params = useLocalSearchParams<{ verified?: string; reset?: string }>();
  const justVerified = params.verified === '1';
  const justReset = params.reset === '1';
  const [email, setEmail] = useState(() => (justVerified || justReset ? getPendingEmail() : ''));
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeRequired, setCodeRequired] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [publicRegistrationEnabled, setPublicRegistrationEnabled] = useState(false);
  const [maintenanceMode, setMaintenanceMode] = useState(false);
  const passwordRef = useRef<FieldHandle>(null);
  const codeRef = useRef<FieldHandle>(null);

  const emailLooksValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const ready = Boolean(emailLooksValid && password && (!codeRequired || code.trim().length >= 6));

  useEffect(() => {
    let mounted = true;
    if (!server) return () => { mounted = false; };
    void api.instanceInfo().then((info) => {
      if (!mounted) return;
      setPublicRegistrationEnabled(info.public_registration_enabled);
      setMaintenanceMode(info.maintenance_mode);
    }).catch(() => undefined);
    return () => { mounted = false; };
  }, [server]);

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, async () => {
        await signIn(await api.login(email.trim(), password, code.trim()));
      });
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

  if (!server) {
    return (
      <AuthSheet back backdropBack compact title="Conecta tu servidor">
        <Notice tone="info" icon="link-outline" title="Elige tu instancia de Aegis" message="La app verifica el dominio y la compatibilidad antes de pedir tus credenciales." />
        <View style={styles.notice}><AppButton title="Conectar a mi servidor" icon="arrow-forward" onPress={() => router.push('/connect-server')} /></View>
      </AuthSheet>
    );
  }

  return (
    <AuthSheet
      back
      backdropBack
      title="Entra a tu cuenta"
      footer={
        <View style={styles.links}>
          <Pressable accessibilityRole="link" hitSlop={6} onPress={() => { if (email.trim()) setPendingEmail(email); router.push('/forgot-password'); }} style={styles.link}>
            <Text style={styles.linkText}>¿La olvidaste?</Text>
          </Pressable>
          {publicRegistrationEnabled && (
            <Pressable accessibilityRole="link" hitSlop={6} onPress={() => router.push('/register')} style={styles.link}>
              <Text style={styles.linkText}>Crear cuenta</Text>
            </Pressable>
          )}
          <Pressable accessibilityRole="link" hitSlop={6} onPress={() => router.push('/connect-server')} style={styles.link}>
            <Text style={styles.linkText}>Cambiar servidor</Text>
          </Pressable>
        </View>
      }
    >
      {!server && <View style={styles.notice}><Notice tone="warning" icon="link-outline" title="Conecta tu servidor" message="Elige tu instancia de Aegis antes de iniciar sesión." /></View>}
      {maintenanceMode && <View style={styles.notice}><Notice tone="warning" icon="construct-outline" title="Aegis está en mantenimiento" message="El inicio de sesión y las escrituras están pausados temporalmente." /></View>}
      {justReset && <View style={styles.notice}><Notice tone="success" icon="checkmark-circle-outline" title="Tu contraseña se cambió" message="Entra con tu contraseña nueva. Cerramos tus otras sesiones por seguridad." /></View>}
      {justVerified && <View style={styles.notice}><Notice tone="success" icon="checkmark-circle-outline" title="Tu correo está confirmado" message="Escribe tu contraseña para entrar." /></View>}
      <Field
        label="Correo"
        icon="mail-outline"
        value={email}
        onChangeText={(text) => { setEmail(text); setError(''); }}
        placeholder="aegis@ejemplo.com"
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
        onChangeText={(text) => { setPassword(text); setError(''); }}
        placeholder="Tu contraseña"
        secure
        textContentType="password"
        autoComplete="password"
        returnKeyType="go"
        onSubmitEditing={() => void submit()}
      />
      {codeRequired && (
        <Field
          ref={codeRef}
          label="Código de tu app de autenticación"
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
          hint="Tu cuenta usa verificación en dos pasos."
        />
      )}
      {!!error && <View style={styles.notice}><Notice tone="danger" title="No pudimos iniciar tu sesión" message={error} /></View>}
      <AppButton title="Entrar" loadingTitle="Entrando…" icon="log-in-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  notice: { marginBottom: 16 },
  links: { width: '100%', flexDirection: 'row', justifyContent: 'space-between', marginTop: 8 },
  link: { minHeight: 44, justifyContent: 'center' },
  linkText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
