import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import { ApiError, api, getConfiguredApiBaseUrl, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { useSession } from '@/services/session';

export default function LoginScreen() {
  const { signIn, server } = useSession();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [codeRequired, setCodeRequired] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [maintenanceMode, setMaintenanceMode] = useState(false);
  const passwordRef = useRef<FieldHandle>(null);
  const codeRef = useRef<FieldHandle>(null);

  const ready = Boolean(server && username.trim() && password && (!codeRequired || code.trim().length >= 6));

  useEffect(() => {
    let mounted = true;
    if (!server) return () => { mounted = false; };
    void api.instanceInfo().then((info) => {
      if (!mounted) return;
      setMaintenanceMode(info.maintenance_mode);
    }).catch(() => undefined);
    return () => { mounted = false; };
  }, [server]);

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      if (!server) throw new ApiError('No se pudo validar el servidor configurado para esta app.', 0);
      await withVerifiedServer(server, async () => {
        await signIn(await api.login(username.trim(), password, code.trim()));
      });
      router.replace('/(tabs)');
    } catch (cause) {
      if (cause instanceof ApiError && cause.totpRequired && !codeRequired) {
        setCodeRequired(true);
        setTimeout(() => codeRef.current?.focus(), 150);
      } else {
        setError(friendlyError(cause, 'No pudimos iniciar tu sesión. Inténtalo de nuevo.'));
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthSheet
      back
      backdropBack
      title="Entra a tu cuenta"
    >
      {!server && (
        <View style={styles.notice}>
          <Notice
            tone="warning"
            icon="server-outline"
            title={getConfiguredApiBaseUrl() ? 'Servidor no disponible' : 'Instalación sin servidor configurado'}
            message={getConfiguredApiBaseUrl()
              ? 'No pudimos verificar el servidor de esta instalación. Aegis volverá a intentarlo automáticamente cuando esté disponible.'
              : 'Quien preparó esta instalación debe configurarle su servidor antes de que puedas iniciar sesión.'}
          />
        </View>
      )}
      {maintenanceMode && <View style={styles.notice}><Notice tone="warning" icon="construct-outline" title="Aegis está en mantenimiento" message="El inicio de sesión y las escrituras están pausados temporalmente." /></View>}
      <Field
        label="Nombre de usuario"
        icon="person-outline"
        value={username}
        onChangeText={(text) => { setUsername(text); setError(''); }}
        placeholder="Tu nombre de usuario"
        autoCapitalize="none"
        textContentType="username"
        autoComplete="username"
        returnKeyType="next"
        onSubmitEditing={() => passwordRef.current?.focus()}
        autoFocus
      />
      <Field
        ref={passwordRef}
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
});
