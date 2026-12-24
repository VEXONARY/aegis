import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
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
import PostgresConnectionForm, { ConnectionErrors, defaultPostgresConnectionFields, validateConnection } from '@/components/PostgresConnectionForm';
import SwitchRow, { RestoreOptions } from '@/components/SwitchRow';
import { friendlyError } from '@/services/messages';
import { testDevicePostgresConnection } from '@/services/deviceConnection';
import { loadDeviceCredentials, removeDeviceCredentials, saveDeviceCredentials } from '@/services/deviceCredentials';
import type { DeviceCredentials } from '@/services/deviceCredentials';
import { getProject, Project, testPostgresConnection, updateProject } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function EditProjectScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { ready, user, request, storageNamespace } = useSession();
  const { notify } = useFeedback();
  const [project, setProject] = useState<Project | null>(null);
  const [name, setName] = useState('');
  const [nameError, setNameError] = useState('');
  const [connection, setConnection] = useState(defaultPostgresConnectionFields());
  const [errors, setErrors] = useState<ConnectionErrors>({});
  const [schedule, setSchedule] = useState('');
  const [active, setActive] = useState(true);
  const [noOwner, setNoOwner] = useState(false);
  const [noPrivileges, setNoPrivileges] = useState(false);
  const [result, setResult] = useState<ConnectionCheckResult | null>(null);
  const [runner, setRunner] = useState<'server' | 'device'>('server');
  const [loading, setLoading] = useState(true);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const value = await getProject(request, Number(id));
      setProject(value);
      const storedCredentials = value.runner === 'device' && storageNamespace
        ? await loadDeviceCredentials(storageNamespace, value.id)
        : null;
      setRunner(value.runner || 'server');
      setName(value.nombre);
      setSchedule(value.schedule || '');
      setActive(value.activo);
      setNoOwner(Boolean(value.backup_options?.no_owner));
      setNoPrivileges(Boolean(value.backup_options?.no_privileges));
      setConnection({
        host: value.connection_info?.host || '',
        port: String(value.connection_info?.port || 5432),
        maintenance_db: value.connection_info?.maintenance_db || '',
        username: value.connection_info?.username || '',
        password: storedCredentials?.password || '',
        sslmode: value.connection_info?.sslmode || 'prefer',
      });
    } catch (error) {
      notify('danger', 'No pudimos abrir los ajustes', friendlyError(error));
      router.back();
    } finally {
      setLoading(false);
    }
  }, [id, notify, request, storageNamespace]);

  useEffect(() => { void load(); }, [load]);

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  const isPostgres = project?.provider === 'postgres';

  function checkConnectionFields() {
    const found = validateConnection(connection, runner);
    setErrors(found);
    return Object.keys(found).length === 0;
  }

  async function testConnection() {
    if (!project || !checkConnectionFields()) return;
    setTesting(true);
    setResult(null);
    try {
      if (runner === 'device') {
        if (Platform.OS !== 'android') {
          setResult({ ok: false, message: 'La prueba de esta conexión está disponible en el Android que ejecutará la copia.' });
          return;
        }
        const response = await testDevicePostgresConnection(connection);
        setResult({ ok: response.ok, latency: response.latency_ms, detail: response.detail });
        return;
      }
      const response = await testPostgresConnection(request, { connection_fields: connection, provider: project.provider, project_id: Number(id) });
      setResult(response.ok ? { ok: true, latency: response.latency_ms, version: response.server_version, detail: response.detalle } : { ok: false, detail: response.detalle });
    } catch (error) {
      setResult({ ok: false, message: friendlyError(error) });
    } finally {
      setTesting(false);
    }
  }

  async function save(deviceScheduleClearConfirmed = false, deviceCredentialRemovalConfirmed = false) {
    if (!project) return;
    if (runner === 'device' && schedule.trim() && !deviceScheduleClearConfirmed) {
      Alert.alert(
        'Quitar copias automáticas',
        'Este Android solo inicia copias manuales. Al continuar, el horario automático quedará vacío.',
        [
          { text: 'Cancelar', style: 'cancel' },
          { text: 'Continuar', style: 'destructive', onPress: () => { void save(true, deviceCredentialRemovalConfirmed); } },
        ],
      );
      return;
    }
    if (project.runner === 'device' && runner !== 'device' && !deviceCredentialRemovalConfirmed) {
      Alert.alert(
        'Quitar la contraseña de este teléfono',
        'Al cambiar al servidor, Aegis borrará la credencial guardada en Android después de guardar los cambios. El servidor necesita una contraseña propia para hacer las copias.',
        [
          { text: 'Cancelar', style: 'cancel' },
          { text: 'Continuar', style: 'destructive', onPress: () => { void save(deviceScheduleClearConfirmed, true); } },
        ],
      );
      return;
    }
    const missingName = !name.trim();
    setNameError(missingName ? 'Ponle un nombre para reconocerla.' : '');
    const validConnection = !isPostgres || checkConnectionFields();
    if (missingName || !validConnection) {
      notify('warning', 'Faltan algunos datos', 'Revisa los campos marcados en rojo.');
      return;
    }
    if (runner === 'device' && !connection.password.trim()) {
      notify('warning', 'Falta la contraseña', 'Vuelve a escribirla para guardarla en el almacenamiento seguro de este Android.');
      return;
    }
    setSaving(true);
    let previousDeviceCredentials: DeviceCredentials | null = null;
    let deviceCredentialsSaved = false;
    let projectUpdateSucceeded = false;
    try {
      if (runner === 'device') {
        if (!storageNamespace) throw new Error('Conecta de nuevo con tu servidor antes de guardar credenciales.');
        previousDeviceCredentials = await loadDeviceCredentials(storageNamespace, Number(id));
        await saveDeviceCredentials(storageNamespace, Number(id), connection);
        deviceCredentialsSaved = true;
      }
      await updateProject(request, Number(id), {
        nombre: name.trim(),
        runner,
        provider: project.provider,
        account_id: project.account_id,
        project_ref: project.project_ref || '',
        ...(isPostgres ? { connection_fields: { ...connection, password: connection.password.trim() } } : {}),
        schedule: runner === 'device' ? '' : schedule.trim(),
        activo: active,
        ...(isPostgres ? { backup_options: { no_owner: noOwner, no_privileges: noPrivileges } } : {}),
      });
      projectUpdateSucceeded = true;
      if (runner !== 'device' && project.runner === 'device') {
        try {
          if (storageNamespace) await removeDeviceCredentials(storageNamespace, Number(id));
        } catch {
          notify('warning', 'Cambios guardados', 'La credencial anterior todavía permanece en el almacenamiento seguro de este teléfono.');
          router.back();
          return;
        }
      }
      notify('success', 'Cambios guardados');
      router.back();
    } catch (error) {
      if (projectUpdateSucceeded) {
        notify('warning', 'Cambios guardados', 'No se pudo terminar una limpieza local. Revisa el almacenamiento seguro de este teléfono.');
        router.back();
        return;
      }
      let detail = friendlyError(error);
      if (deviceCredentialsSaved) {
        try {
          if (previousDeviceCredentials) {
            if (!storageNamespace) throw new Error('Falta la cuenta asociada a estas credenciales.');
            await saveDeviceCredentials(storageNamespace, Number(id), {
              host: previousDeviceCredentials.host,
              port: String(previousDeviceCredentials.port),
              maintenance_db: previousDeviceCredentials.database,
              username: previousDeviceCredentials.user,
              password: previousDeviceCredentials.password,
              sslmode: previousDeviceCredentials.sslmode,
            });
          } else {
            if (storageNamespace) await removeDeviceCredentials(storageNamespace, Number(id));
          }
        } catch {
          detail += ' No se pudo restaurar el valor anterior guardado en este teléfono.';
        }
      }
      notify('danger', 'No pudimos guardar los cambios', detail);
    } finally {
      setSaving(false);
    }
  }

  if (loading || !project) {
    return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  }

  return (
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            <FormSection title="Nombre">
              <Field label="Nombre" icon="pricetag-outline" value={name} onChangeText={(text) => { setName(text); setNameError(''); }} autoCapitalize="sentences" error={nameError} />
            </FormSection>

            <FormSection title="Conexión" subtitle={isPostgres ? 'Cambia solo lo que sea necesario.' : undefined}>
              {isPostgres ? (
                <>
                  <BackupRunnerPicker value={runner} onChange={(next) => { setRunner(next); setResult(null); }} />
                  <PostgresConnectionForm
                    value={connection}
                    errors={errors}
                    runner={runner}
                    onChange={(next) => { setConnection(next); setResult(null); setErrors({}); }}
                    passwordPlaceholder={project.connection_info?.has_password ? 'Sin cambios' : 'Contraseña de la base'}
                    passwordHint={project.connection_info?.has_password ? 'Déjala vacía para mantener la contraseña actual.' : undefined}
                  />
                  {runner === 'device' ? (
                    <>
                      <View style={styles.notice}><Notice tone="info" icon="phone-portrait-outline" title="Copia desde Android" message="El teléfono que ejecute la copia necesita una ruta a PostgreSQL y guarda su contraseña en almacenamiento seguro. Para 127.0.0.1, usa la IP LAN o Tailscale del equipo donde está PostgreSQL." /></View>
                      {Platform.OS === 'android' ? (
                        <ConnectionCheck executor="device" result={result} testing={testing} onTest={() => void testConnection()} />
                      ) : (
                        <Notice tone="info" title="Prueba disponible en Android" message="Abre estos ajustes en el teléfono Android que ejecutará la copia para comprobar la conexión." />
                      )}
                    </>
                  ) : <ConnectionCheck result={result} testing={testing} onTest={() => void testConnection()} />}
                </>
              ) : (
                <View style={styles.notice}>
                  <Notice tone="info" icon="cloud-outline" title="Esta base viene de Supabase" message="Supabase administra su conexión, así que aquí solo puedes cambiar el nombre, las copias automáticas y si está activa." />
                </View>
              )}
            </FormSection>

            <FormSection title="Copias">
              {runner === 'device' ? (
                <Notice tone={schedule.trim() ? 'warning' : 'info'} icon="phone-portrait-outline" title="Copias manuales desde Android" message={schedule.trim() ? 'Al guardar se quitará el horario, después de confirmarlo.' : 'Este teléfono debe estar encendido y conectado. Para horarios automáticos, elige el ejecutor del servidor.'} />
              ) : <BackupSchedulePicker value={schedule} onChange={setSchedule} />}
              {isPostgres && <RestoreOptions noOwner={noOwner} noPrivileges={noPrivileges} onNoOwner={setNoOwner} onNoPrivileges={setNoPrivileges} />}
            </FormSection>

            <FormSection title="Estado">
              <SwitchRow
                label={active ? 'Base activa' : 'Base en pausa'}
                detail={active ? 'Aegis hace las copias automáticas según el horario.' : 'Aegis no hará copias automáticas hasta que la actives.'}
                value={active}
                onChange={setActive}
              />
              <View style={styles.gap} />
            </FormSection>

            <AppButton title="Guardar cambios" loadingTitle="Guardando…" icon="checkmark" loading={saving} onPress={() => void save()} />
            <View style={styles.cancel}><AppButton title="Descartar cambios" variant="quiet" disabled={saving} onPress={() => router.back()} /></View>
            <Text style={styles.reference}>Identificador interno: {project.slug}</Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 8, paddingBottom: 40 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  notice: { marginBottom: 16 },
  gap: { height: 8 },
  cancel: { marginTop: 6 },
  reference: { color: theme.colors.textMuted, fontSize: 12, textAlign: 'center', marginTop: 14 },
});
