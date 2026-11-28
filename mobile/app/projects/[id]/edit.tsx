import { Redirect, router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import PostgresConnectionForm, { defaultPostgresConnectionFields } from '@/components/PostgresConnectionForm';
import AppButton from '@/components/AppButton';
import BackupSchedulePicker from '@/components/BackupSchedulePicker';
import { getProject, Project, testPostgresConnection, updateProject } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function EditProjectScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { user, request } = useSession();
  const [project, setProject] = useState<Project | null>(null);
  const [name, setName] = useState('');
  const [connection, setConnection] = useState(defaultPostgresConnectionFields());
  const [schedule, setSchedule] = useState('');
  const [active, setActive] = useState(true);
  const [noOwner, setNoOwner] = useState(false);
  const [noPrivileges, setNoPrivileges] = useState(false);
  const [testResult, setTestResult] = useState('');
  const [testFailed, setTestFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const value = await getProject(request, Number(id));
      setProject(value);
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
        password: '',
        sslmode: value.connection_info?.sslmode || 'prefer',
      });
    } catch (error) {
      Alert.alert('No se pudo cargar el proyecto', error instanceof Error ? error.message : 'Intenta de nuevo.');
      router.back();
    } finally {
      setLoading(false);
    }
  }, [id, request]);

  useEffect(() => { void load(); }, [load]);

  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  function canTest() {
    return Boolean(connection.host.trim() && connection.maintenance_db.trim() && connection.port.trim());
  }

  async function testConnection() {
    if (!project) return;
    if (project.provider !== 'postgres') {
      Alert.alert('No disponible', 'La prueba por campos está disponible para conexiones PostgreSQL directas.');
      return;
    }
    if (!canTest()) {
      Alert.alert('Faltan datos', 'Completa host, puerto y base de datos de mantenimiento para probar la conexión.');
      return;
    }
    setTesting(true);
    setTestResult('');
    try {
      const result = await testPostgresConnection(request, {
        connection_fields: connection,
        provider: project.provider,
        project_id: Number(id),
      });
      setTestFailed(!result.ok);
      setTestResult((result.detalle || 'Resultado de conexión') +
        (result.server_version ? ' · PostgreSQL ' + result.server_version : '') +
        (result.latency_ms != null ? ' · ' + result.latency_ms + ' ms' : ''));
    } catch (error) {
      setTestFailed(true);
      setTestResult(error instanceof Error ? error.message : 'No se pudo probar la conexión.');
    } finally {
      setTesting(false);
    }
  }

  async function save() {
    if (!project || !name.trim()) {
      Alert.alert('Falta el nombre', 'El nombre visible es obligatorio.');
      return;
    }
    if (project.provider === 'postgres' && (!connection.host.trim() || !connection.maintenance_db.trim())) {
      Alert.alert('Faltan datos', 'Host y base de datos de mantenimiento son obligatorios.');
      return;
    }
    setSaving(true);
    const payload = {
      nombre: name.trim(),
      provider: project.provider,
      account_id: project.account_id,
      project_ref: project.project_ref || '',
      ...(project.provider === 'postgres'
        ? { connection_fields: { ...connection, password: connection.password.trim() } }
        : {}),
      schedule: schedule.trim(),
      activo: active,
      ...(project.provider === 'postgres' ? { backup_options: { no_owner: noOwner, no_privileges: noPrivileges } } : {}),
    };
    try {
      await updateProject(request, Number(id), payload);
      router.back();
    } catch (error) {
      Alert.alert('No se pudo actualizar el proyecto', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setSaving(false);
    }
  }

  if (loading || !project) return <SafeAreaView style={styles.safe}><ActivityIndicator style={styles.loader} color="#2563eb" /></SafeAreaView>;

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={styles.safe} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <Text style={styles.kicker}>{project.provider === 'supabase' ? 'SUPABASE' : 'POSTGRESQL'}</Text>
          <Text style={styles.title}>Editar proyecto</Text>
          <Text style={styles.slug}>{project.slug}</Text>
          <Text style={styles.section}>General</Text>
          <Text style={styles.label}>Nombre visible <Text style={styles.required}>*</Text></Text>
          <TextInput value={name} onChangeText={setName} style={styles.input} accessibilityLabel="Nombre visible" />

          {project.provider === 'postgres' ? (
            <>
              <PostgresConnectionForm
                value={connection}
                onChange={(next) => { setConnection(next); setTestResult(''); }}
                passwordLabel="Contraseña"
                passwordPlaceholder={project.connection_info?.has_password ? 'Vacío para conservar la actual' : 'Contraseña de la base de datos'}
                passwordHint={project.connection_info?.has_password ? 'Deja la contraseña vacía para conservar la actual.' : undefined}
                showPasswordHint={Boolean(project.connection_info?.has_password)}
              />
              <AppButton title="Comprobar conexión" icon="pulse-outline" variant="secondary" loading={testing} disabled={!canTest()} onPress={() => void testConnection()} />
              {!!testResult && <Text accessibilityRole="alert" style={[styles.result, testFailed && styles.error]}>{testResult}</Text>}
            </>
          ) : (
            <View style={styles.infoBox}>
              <Text style={styles.infoTitle}>Conexión administrada por Supabase</Text>
              <Text style={styles.infoText}>Esta conexión se importó desde Supabase. La URI cifrada se conserva en el servidor; por ahora edita nombre, programación y estado desde aquí.</Text>
              {!!project.connection_masked && <Text style={styles.infoMasked}>{project.connection_masked}</Text>}
            </View>
          )}
          <View style={styles.schedule}><BackupSchedulePicker value={schedule} onChange={setSchedule} /></View>
          {project.provider === 'postgres' && <View style={styles.options}>
            <Text style={styles.optionsTitle}>Compatibilidad de restauración</Text>
            <Option label="Usar el usuario del nuevo servidor como propietario" value={noOwner} onChange={setNoOwner} />
            <Option label="Omitir los permisos originales" value={noPrivileges} onChange={setNoPrivileges} />
          </View>}
          <View style={styles.activeRow}><Text style={styles.activeText}>Proyecto activo</Text><Switch value={active} onValueChange={setActive} trackColor={{ true: '#2563eb' }} /></View>
          <AppButton title="Guardar cambios" icon="checkmark-circle-outline" loading={saving} disabled={!name.trim()} onPress={() => void save()} />
          <Pressable onPress={() => router.back()} style={styles.cancel}><Text style={styles.cancelText}>Cancelar</Text></Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function Option({ label, value, onChange }: { label: string; value: boolean; onChange: (value: boolean) => void }) {
  return <View style={styles.optionRow}><Text style={styles.optionLabel}>{label}</Text><Switch value={value} onValueChange={onChange} trackColor={{ true: '#2563eb' }} /></View>;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  loader: { flex: 1 },
  content: { padding: theme.spacing.lg, paddingBottom: 36 },
  kicker: { color: theme.colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1.3, marginTop: 6 },
  title: { color: theme.colors.text, fontSize: 28, fontWeight: '800', marginTop: 7 },
  slug: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 5 },
  section: { color: theme.colors.text, fontSize: 16, fontWeight: '700', marginTop: 8, marginBottom: 2 },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '700', marginTop: 20, marginBottom: 8 },
  optional: { color: theme.colors.textMuted, fontWeight: '500' },
  required: { color: theme.colors.danger },
  input: { minHeight: 52, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: theme.radius.small, paddingHorizontal: 14, color: theme.colors.text, fontSize: 15 },
  hint: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 18, marginTop: 7 },
  infoBox: { borderWidth: 1, borderColor: theme.colors.primarySoft, backgroundColor: theme.colors.surfaceSoft, borderRadius: theme.radius.medium, padding: 15, marginTop: 18 },
  infoTitle: { color: theme.colors.primaryDark, fontSize: 14, fontWeight: '700' },
  infoText: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 6 },
  infoMasked: { color: theme.colors.textSecondary, fontSize: 12, marginTop: 8, fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }) },
  schedule: { marginTop: 24 },
  result: { color: theme.colors.success, fontSize: 13, lineHeight: 19, marginTop: 9 },
  error: { color: theme.colors.danger },
  options: { borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 16, marginTop: 20 },
  optionsTitle: { color: theme.colors.text, fontWeight: '700', marginBottom: 7 },
  optionRow: { minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  optionLabel: { flex: 1, paddingRight: 10, color: theme.colors.textSecondary, fontSize: 13, fontWeight: '600' },
  activeRow: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14 },
  activeText: { color: theme.colors.text, fontSize: 14, fontWeight: '700' },
  cancel: { minHeight: 44, alignItems: 'center', justifyContent: 'center', marginTop: 6 },
  cancelText: { color: '#64748b', fontWeight: '700' },
});
