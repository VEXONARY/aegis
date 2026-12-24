import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import BackupSchedulePicker from '@/components/BackupSchedulePicker';
import BackupRunnerPicker from '@/components/BackupRunnerPicker';
import ConnectionCheck, { ConnectionCheckResult } from '@/components/ConnectionCheck';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import Notice from '@/components/Notice';
import { RestoreOptions } from '@/components/SwitchRow';
import PostgresConnectionForm, { ConnectionErrors, defaultPostgresConnectionFields, validateConnection } from '@/components/PostgresConnectionForm';
import { friendlyError } from '@/services/messages';
import { testDevicePostgresConnection } from '@/services/deviceConnection';
import { archiveProject, createPostgresProject, testPostgresConnection } from '@/services/projects';
import { saveDeviceCredentials } from '@/services/deviceCredentials';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function NewProjectScreen() {
  const { ready, user, request, storageNamespace } = useSession();
  const { notify } = useFeedback();
  const [name, setName] = useState('');
  const [nameError, setNameError] = useState('');
  const [connection, setConnection] = useState(defaultPostgresConnectionFields());
  const [errors, setErrors] = useState<ConnectionErrors>({});
  const [schedule, setSchedule] = useState('0 3 * * *');
  const [noOwner, setNoOwner] = useState(true);
  const [noPrivileges, setNoPrivileges] = useState(true);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<ConnectionCheckResult | null>(null);
  const [runner, setRunner] = useState<'server' | 'device'>('server');

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  function checkConnectionFields() {
    const found = validateConnection(connection, runner);
    setErrors(found);
    return Object.keys(found).length === 0;
  }

  function chooseRunner(next: 'server' | 'device') {
    const applyRunner = () => {
      setRunner(next);
      if (next === 'device') setSchedule('');
      setResult(null);
    };
    if (next === 'device' && schedule.trim()) {
      Alert.alert(
        'Quitar copias automáticas',
        'Este Android solo inicia copias manuales. Al continuar, el horario automático quedará vacío.',
        [
          { text: 'Cancelar', style: 'cancel' },
          { text: 'Continuar', style: 'destructive', onPress: applyRunner },
        ],
      );
      return;
    }
    applyRunner();
  }

  async function testConnection() {
    if (!checkConnectionFields()) return;
    setTesting(true);
    setResult(null);
    try {
      if (runner === 'device') {
        const response = await testDevicePostgresConnection(connection);
        setResult({ ok: response.ok, latency: response.latency_ms, detail: response.detail });
        return;
      }
      const response = await testPostgresConnection(request, { connection_fields: connection });
      setResult(response.ok ? { ok: true, latency: response.latency_ms, version: response.server_version, detail: response.detalle } : { ok: false, detail: response.detalle });
    } catch (error) {
      setResult({ ok: false, message: friendlyError(error) });
    } finally {
      setTesting(false);
    }
  }

  async function save() {
    const missingName = !name.trim();
    setNameError(missingName ? 'Ponle un nombre para reconocerla.' : '');
    const validConnection = checkConnectionFields();
    if (runner === 'device' && !connection.password.trim()) {
      notify('warning', 'Falta la contraseña', 'La contraseña se guardará solo en este Android.');
      return;
    }
    if (missingName || !validConnection) {
      notify('warning', 'Faltan algunos datos', 'Revisa los campos marcados en rojo.');
      return;
    }
    setSaving(true);
    try {
      const created = await createPostgresProject(request, {
        nombre: name.trim(),
        connection_fields: connection,
        schedule: schedule.trim(),
        backup_options: { no_owner: noOwner, no_privileges: noPrivileges },
        runner,
      });
      if (runner === 'device') {
        try {
          if (!storageNamespace) throw new Error('Conecta de nuevo con tu servidor antes de guardar credenciales.');
          await saveDeviceCredentials(storageNamespace, created.id, connection);
        } catch (error) {
          try {
            await archiveProject(request, created.id);
          } catch {
            throw new Error('Aegis creó el registro, pero Android no pudo guardar la contraseña. El registro quedó sin credenciales y se debe revisar antes de usarlo.');
          }
          throw error;
        }
      }
      notify('success', `${name.trim()} está conectada`, schedule ? 'Las copias automáticas ya están programadas.' : 'Haz tu primera copia desde la tarjeta de la base.');
      router.replace('/(tabs)');
    } catch (error) {
      notify('danger', 'No pudimos guardar la base', friendlyError(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            <Text style={styles.intro}>Tres pasos y tu base quedará protegida. Si no tienes los datos a mano, pídelos a tu proveedor de hosting.</Text>

            <FormSection step={1} title="Ponle un nombre" subtitle="Solo para que la reconozcas en la app.">
              <Field label="Nombre" icon="pricetag-outline" value={name} onChangeText={(text) => { setName(text); setNameError(''); }} placeholder="Por ejemplo, Tienda en línea" autoCapitalize="sentences" error={nameError} />
            </FormSection>

            <FormSection step={2} title="¿Dónde está tu base?" subtitle={runner === 'device' ? 'La contraseña se guardará solo en el almacenamiento seguro de este Android.' : 'Datos para que el servidor de Aegis pueda entrar. Se guardan cifrados.'}>
              <BackupRunnerPicker value={runner} onChange={chooseRunner} />
              <PostgresConnectionForm value={connection} errors={errors} runner={runner} onChange={(next) => { setConnection(next); setResult(null); setErrors({}); }} />
              {runner === 'device' ? (
                <>
                  <View style={styles.runnerNotice}><Notice tone="info" icon="phone-portrait-outline" title="La copia se hará en este teléfono" message="Usa una IP accesible desde el teléfono, por ejemplo la IP de tu PC en Tailscale. 127.0.0.1 apunta al propio teléfono." /></View>
                  <ConnectionCheck executor="device" result={result} testing={testing} onTest={() => void testConnection()} />
                </>
              ) : <ConnectionCheck result={result} testing={testing} onTest={() => void testConnection()} />}
            </FormSection>

            <FormSection step={3} title="¿Cada cuánto copiar?">
              {runner === 'device' ? (
                <Notice tone="info" icon="phone-portrait-outline" title="Copias manuales desde Android" message="Este teléfono debe estar encendido y conectado. Para horarios automáticos, elige el ejecutor del servidor." />
              ) : <BackupSchedulePicker value={schedule} onChange={setSchedule} />}
              <RestoreOptions noOwner={noOwner} noPrivileges={noPrivileges} onNoOwner={setNoOwner} onNoPrivileges={setNoPrivileges} />
            </FormSection>

            <AppButton title="Guardar y proteger" loadingTitle="Guardando…" icon="shield-checkmark-outline" loading={saving} onPress={() => void save()} />
            <View style={styles.cancel}><AppButton title="Cancelar" variant="quiet" disabled={saving} onPress={() => router.back()} /></View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  content: { padding: 20, paddingTop: 8, paddingBottom: 40 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  intro: { color: theme.colors.textSecondary, ...theme.type.body, marginBottom: 18 },
  cancel: { marginTop: 6 },
  runnerNotice: { marginTop: 10 },
});
