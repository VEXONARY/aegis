import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import BackupSchedulePicker from '@/components/BackupSchedulePicker';
import ConnectionCheck, { ConnectionCheckResult } from '@/components/ConnectionCheck';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import Notice from '@/components/Notice';
import PostgresConnectionForm, { ConnectionErrors, defaultPostgresConnectionFields, validateConnection } from '@/components/PostgresConnectionForm';
import SwitchRow, { RestoreOptions } from '@/components/SwitchRow';
import { friendlyError } from '@/services/messages';
import { loadDeviceCredentials, removeDeviceCredentials } from '@/services/deviceCredentials';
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
  const [loadedDevicePassword, setLoadedDevicePassword] = useState(false);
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
      setLoadedDevicePassword(Boolean(storedCredentials?.password));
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
  const needsServerMigration = project?.runner === 'device';

  function checkConnectionFields() {
    const found = validateConnection(connection);
    setErrors(found);
    return Object.keys(found).length === 0;
  }

  async function testConnection() {
    if (!project || !checkConnectionFields()) return;
    setTesting(true);
    setResult(null);
    try {
      const response = await testPostgresConnection(request, {
        connection_fields: connection,
        provider: project.provider,
        ...(needsServerMigration ? {} : { project_id: Number(id) }),
      });
      setResult(response.ok ? { ok: true, latency: response.latency_ms, version: response.server_version, detail: response.detalle } : { ok: false, detail: response.detalle });
    } catch (error) {
      setResult({ ok: false, message: friendlyError(error) });
    } finally {
      setTesting(false);
    }
  }

  async function save(migrationConfirmed = false) {
    if (!project) return;
    const missingName = !name.trim();
    setNameError(missingName ? 'Ponle un nombre para reconocerla.' : '');
    const validConnection = !isPostgres || checkConnectionFields();
    if (missingName || !validConnection) {
      notify('warning', 'Faltan algunos datos', 'Revisa los campos marcados en rojo.');
      return;
    }
    if (needsServerMigration && !connection.password.trim()) {
      notify('warning', 'Falta la contraseña', 'Escribe la contraseña de PostgreSQL para que el servidor Aegis pueda hacer las copias.');
      return;
    }
    if (needsServerMigration && (!result?.ok || /omitid|skipp/i.test(result.detail ?? ''))) {
      notify('warning', 'Prueba la conexión de Aegis', 'Antes de migrar, confirma que el servidor Aegis puede conectarse a PostgreSQL.');
      return;
    }
    if (needsServerMigration && !storageNamespace) {
      notify('danger', 'No pudimos identificar esta instalación', 'Vuelve a conectar con el servidor de Aegis antes de migrar el proyecto.');
      return;
    }
    if (needsServerMigration && !migrationConfirmed) {
      Alert.alert(
        'Usar el servidor de Aegis',
        'Las copias manuales y automáticas se ejecutarán en Aegis. La contraseña de PostgreSQL se enviará y guardará cifrada en ese servidor. Después de guardar, Aegis eliminará la credencial de este teléfono.',
        [
          { text: 'Cancelar', style: 'cancel' },
          { text: 'Continuar', onPress: () => { void save(true); } },
        ],
      );
      return;
    }
    setSaving(true);
    let projectUpdateSucceeded = false;
    try {
      await updateProject(request, Number(id), {
        nombre: name.trim(),
        runner: 'server',
        provider: project.provider,
        account_id: project.account_id,
        project_ref: project.project_ref || '',
        ...(isPostgres ? { connection_fields: { ...connection, password: connection.password.trim() } } : {}),
        schedule: schedule.trim(),
        activo: active,
        ...(isPostgres ? { backup_options: { no_owner: noOwner, no_privileges: noPrivileges } } : {}),
      });
      projectUpdateSucceeded = true;
      if (needsServerMigration) {
        try {
          await removeDeviceCredentials(storageNamespace!, Number(id));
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
      notify('danger', 'No pudimos guardar los cambios', friendlyError(error));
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

            <FormSection title="Conexión" subtitle={isPostgres ? 'Aegis se conectará a PostgreSQL y ejecutará las copias. Cambia solo lo que sea necesario.' : undefined}>
              {isPostgres ? (
                <>
                  {needsServerMigration && (
                    <View style={styles.notice}>
                      <Notice
                        tone="warning"
                        icon="server-outline"
                        title="Este proyecto aún usaba Android"
                        message={loadedDevicePassword
                          ? 'La contraseña guardada en este teléfono se transferirá a Aegis. Todas las copias se ejecutarán desde el servidor.'
                          : 'Escribe la contraseña de PostgreSQL para transferir la conexión a Aegis. Todas las copias se ejecutarán desde el servidor.'}
                      />
                    </View>
                  )}
                  <PostgresConnectionForm
                    value={connection}
                    errors={errors}
                    onChange={(next) => { setConnection(next); setResult(null); setErrors({}); }}
                    passwordPlaceholder={project.connection_info?.has_password ? 'Sin cambios' : 'Contraseña de la base'}
                    passwordHint={project.connection_info?.has_password ? 'Déjala vacía para mantener la contraseña actual.' : undefined}
                    passwordOptional={!needsServerMigration && !project.connection_info?.has_password}
                  />
                  <ConnectionCheck result={result} testing={testing} onTest={() => void testConnection()} />
                </>
              ) : (
                <View style={styles.notice}>
                  <Notice tone="info" icon="cloud-outline" title="Esta base viene de Supabase" message="Supabase administra su conexión, así que aquí solo puedes cambiar el nombre, las copias automáticas y si está activa." />
                </View>
              )}
            </FormSection>

            <FormSection title="Copias">
              <BackupSchedulePicker value={schedule} onChange={setSchedule} />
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
