import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import { useFeedback } from '@/components/Feedback';
import Field, { FieldHandle } from '@/components/Field';
import Notice from '@/components/Notice';
import PasswordRequirements from '@/components/PasswordRequirements';
import { ApiError, api, withVerifiedServer } from '@/services/api';
import { friendlyError } from '@/services/messages';
import { useSession } from '@/services/session';
import { setPendingEmail } from '@/services/pendingEmail';
import { passwordIsStrong } from '@/services/passwordRules';
import { theme } from '@/theme';

const EMAIL_SHAPE = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;
const USERNAME_SHAPE = /^[A-Za-z0-9._-]{3,32}$/;
const USERNAME_TAKEN = 'Ese nombre de usuario ya está en uso. Prueba con otro.';
const EMAIL_TAKEN = 'Ese correo ya tiene una cuenta. Inicia sesión o recupera tu contraseña.';

export default function RegisterScreen() {
  const { server } = useSession();
  const { notify } = useFeedback();
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [registrationState, setRegistrationState] = useState<'checking' | 'enabled' | 'disabled' | 'unreachable'>('checking');
  // Último valor (normalizado) que el servidor dijo que ya está en uso.
  const [takenUsername, setTakenUsername] = useState('');
  const [takenEmail, setTakenEmail] = useState('');
  const emailRef = useRef<FieldHandle>(null);
  const passwordRef = useRef<FieldHandle>(null);
  const confirmationRef = useRef<FieldHandle>(null);

  const cleanUsername = username.trim().toLowerCase();
  const cleanEmail = email.trim().toLowerCase();
  const usernameTaken = Boolean(cleanUsername) && cleanUsername === takenUsername;
  const emailTaken = Boolean(cleanEmail) && cleanEmail === takenEmail;
  const matches = Boolean(confirmation) && password === confirmation;
  const emailLooksValid = EMAIL_SHAPE.test(email.trim());
  const ready = Boolean(username.trim()) && emailLooksValid && passwordIsStrong(password) && matches
    && !usernameTaken && !emailTaken;

  useEffect(() => {
    let mounted = true;
    if (!server) {
      setRegistrationState('unreachable');
      return () => { mounted = false; };
    }
    void api.instanceInfo().then((info) => {
      if (mounted) setRegistrationState(info.public_registration_enabled ? 'enabled' : 'disabled');
    }).catch(() => {
      if (mounted) setRegistrationState('unreachable');
    });
    return () => { mounted = false; };
  }, [server]);

  /** Al salir del campo pregunta al servidor si el valor ya está en uso. Si falla
   * la red no se avisa: el registro lo vuelve a comprobar al enviarlo. */
  async function checkUsername() {
    if (!USERNAME_SHAPE.test(username.trim())) return;
    if (!server) return;
    const value = cleanUsername;
    try {
      const result = await withVerifiedServer(server, () => api.checkAvailability({ username: value }));
      setTakenUsername((prev) => (result.username === false ? value : prev === value ? '' : prev));
    } catch {
      // Sin aviso: se comprueba de nuevo al enviar.
    }
  }

  async function checkEmail() {
    if (!emailLooksValid) return;
    if (!server) return;
    const value = cleanEmail;
    try {
      const result = await withVerifiedServer(server, () => api.checkAvailability({ email: value }));
      setTakenEmail((prev) => (result.email === false ? value : prev === value ? '' : prev));
    } catch {
      // Sin aviso: se comprueba de nuevo al enviar.
    }
  }

  async function submit() {
    if (!ready || loading) return;
    setError('');
    setLoading(true);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      await withVerifiedServer(server, () => api.register({ username: username.trim(), email: cleanEmail, password }));
      notify('success', 'Revisa tu correo', 'Te enviamos un código para activar tu cuenta.');
      setPendingEmail(cleanEmail);
      router.replace({ pathname: '/verify', params: { sent: '1' } });
    } catch (cause) {
      // Un 409 del servidor se muestra debajo del campo que lo causa.
      if (cause instanceof ApiError && cause.status === 409) {
        if (cause.message.toLowerCase().includes('correo')) setTakenEmail(cleanEmail);
        else setTakenUsername(cleanUsername);
        return;
      }
      setError(friendlyError(cause, 'No pudimos crear tu cuenta. Inténtalo de nuevo.'));
    } finally {
      setLoading(false);
    }
  }

  if (registrationState !== 'enabled') {
    const checking = registrationState === 'checking';
    const unreachable = registrationState === 'unreachable';
    return (
      <AuthSheet back backdropBack compact title={checking ? 'Conectando con Aegis' : 'Registro no disponible'}>
        <Notice
          tone={checking ? 'info' : 'warning'}
          icon={checking ? 'cloud-outline' : unreachable ? 'cloud-offline-outline' : 'lock-closed-outline'}
          title={checking ? 'Comprobando el servidor' : unreachable ? 'No pudimos conectar con Aegis' : 'El registro público está cerrado'}
          message={checking ? 'Estamos verificando si esta instancia permite nuevas cuentas.' : unreachable ? 'Comprueba la conexión con el servidor e inténtalo de nuevo.' : 'Pídele a quien administra este servidor que cree tu cuenta.'}
        />
        <View style={styles.error}>
          {!server && <AppButton title="Conectar servidor" icon="link-outline" onPress={() => router.push('/connect-server')} />}
          <AppButton title="Volver a iniciar sesión" icon="log-in-outline" onPress={() => router.replace('/login')} />
        </View>
      </AuthSheet>
    );
  }

  return (
    <AuthSheet
      back
      backdropBack
      compact
      title="Crea tu cuenta"
      footer={
        <Pressable accessibilityRole="link" onPress={() => router.replace('/login')} style={styles.link}>
          <Text style={styles.linkText}>Ya tengo cuenta</Text>
        </Pressable>
      }
    >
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
        onBlur={() => void checkUsername()}
        error={usernameTaken ? USERNAME_TAKEN : undefined}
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
        onSubmitEditing={() => passwordRef.current?.focus()}
        onBlur={() => void checkEmail()}
        error={email.trim() && !emailLooksValid ? 'Revisa el correo: debe parecerse a aegis@ejemplo.com.' : emailTaken ? EMAIL_TAKEN : undefined}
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
      <PasswordRequirements password={password} confirmation={confirmation} />
      {!!error && <View style={styles.error}><Notice tone="danger" title="No pudimos crear tu cuenta" message={error} /></View>}
      <AppButton title="Crear mi cuenta" loadingTitle="Creando tu cuenta…" icon="sparkles-outline" loading={loading} disabled={!ready} onPress={() => void submit()} />
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  error: { marginBottom: 16 },
  link: { minHeight: 44, justifyContent: 'center', marginTop: 6 },
  linkText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '700' },
});
