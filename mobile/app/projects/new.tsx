import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import PostgresConnectionForm, { defaultPostgresConnectionFields } from '@/components/PostgresConnectionForm';
import AppButton from '@/components/AppButton';
import BackupSchedulePicker from '@/components/BackupSchedulePicker';
import { createPostgresProject, testPostgresConnection } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function NewProjectScreen() {
  const { user, request } = useSession();
  const [slug, setSlug] = useState('');
  const [name, setName] = useState('');
  const [connection, setConnection] = useState(defaultPostgresConnectionFields());
  const [schedule, setSchedule] = useState('');
  const [noOwner, setNoOwner] = useState(true);
  const [noPrivileges, setNoPrivileges] = useState(true);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState('');
  const [testFailed, setTestFailed] = useState(false);

  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  function canTest() {
    return Boolean(connection.host.trim() && connection.maintenance_db.trim() && connection.port.trim());
  }

  async function testConnection() {
    if (!canTest()) {
      Alert.alert('Faltan datos', 'Completa host, puerto y base de datos de mantenimiento para probar la conexión.');
      return;
    }
    setTesting(true);
    setTestResult('');
    try {
      const result = await testPostgresConnection(request, { connection_fields: connection });
      setTestFailed(!result.ok);
      const version = result.server_version ? ' · PostgreSQL ' + result.server_version : '';
      const latency = result.latency_ms != null ? ' · ' + result.latency_ms + ' ms' : '';
      setTestResult((result.detalle || (result.ok ? 'Conexión correcta' : 'No se pudo conectar')) + version + latency);
    } catch (error) {
      setTestFailed(true);
      setTestResult(error instanceof Error ? error.message : 'No se pudo probar la conexión.');
    } finally {
      setTesting(false);
    }
  }

  async function createProject() {
    if (!name.trim() || !connection.host.trim() || !connection.maintenance_db.trim()) {
      Alert.alert('Completa los datos', 'Nombre, host y base de datos de mantenimiento son obligatorios.');
      return;
    }
    setSaving(true);
    try {
      await createPostgresProject(request, {
        slug: slug.trim(),
        nombre: name.trim(),
        connection_fields: connection,
        schedule: schedule.trim(),
        backup_options: { no_owner: noOwner, no_privileges: noPrivileges },
      });
      router.replace('/(tabs)');
    } catch (error) {
      Alert.alert('No se pudo crear el proyecto', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView style={styles.safe} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <Text style={styles.kicker}>NUEVA CONEXIÓN</Text>
          <Text style={styles.title}>Conecta tu base</Text>
          <Text style={styles.intro}>Añade los datos de acceso para empezar a cuidar tus copias. Guardamos las credenciales de forma protegida.</Text>

          <Text style={styles.section}>General</Text>
          <Text style={styles.label}>¿Cómo quieres llamarla? <Text style={styles.required}>*</Text></Text>
          <TextInput value={name} onChangeText={setName} placeholder="Por ejemplo, Producción" placeholderTextColor={theme.colors.textMuted} style={styles.input} autoCapitalize="sentences" accessibilityLabel="Nombre de la conexión" />

          <PostgresConnectionForm
            value={connection}
            onChange={(next) => { setConnection(next); setTestResult(''); }}
            passwordLabel="Contraseña"
            passwordPlaceholder="Contraseña de la base de datos"
          />
          <AppButton title="Comprobar conexión" icon="pulse-outline" variant="secondary" loading={testing} disabled={!canTest()} onPress={() => void testConnection()} />
          {!!testResult && <Text accessibilityRole="alert" style={[styles.testResult, testFailed && styles.testError]}>{testResult}</Text>}

          <View style={styles.schedule}><BackupSchedulePicker value={schedule} onChange={setSchedule} /></View>

          <View style={styles.optionsCard}>
            <Text style={styles.optionsTitle}>Opciones para recuperar tus datos</Text>
            <Text style={styles.hint}>Ayudan cuando recuperas una copia en otro servidor.</Text>
            <View style={styles.switchRow}>
              <Text style={styles.switchLabel}>Adaptar propietarios al nuevo servidor</Text>
              <Switch value={noOwner} onValueChange={setNoOwner} trackColor={{ true: theme.colors.primary }} />
            </View>
            <View style={styles.switchRow}>
              <Text style={styles.switchLabel}>Omitir permisos originales</Text>
              <Switch value={noPrivileges} onValueChange={setNoPrivileges} trackColor={{ true: theme.colors.primary }} />
            </View>
            <Text style={styles.hint}>Recomendado al restaurar en otro servidor con usuarios distintos.</Text>
          </View>

          <AppButton title="Guardar conexión" icon="checkmark-circle-outline" loading={saving} disabled={!name.trim() || !connection.host.trim() || !connection.maintenance_db.trim()} onPress={() => void createProject()} />
          <Pressable disabled={saving} onPress={() => router.back()} style={styles.cancelButton}><Text style={styles.cancelText}>Cancelar</Text></Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: theme.spacing.lg, paddingBottom: 38 },
  kicker: { color: theme.colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1.3, marginTop: 6 },
  title: { color: theme.colors.text, fontSize: 28, fontWeight: '800', marginTop: 7 },
  intro: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21, marginTop: 8, marginBottom: 22 },
  section: { color: theme.colors.text, fontSize: 16, fontWeight: '700', marginTop: 8, marginBottom: 2 },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '700', marginTop: 17, marginBottom: 8 },
  optional: { color: theme.colors.textMuted, fontWeight: '500' },
  required: { color: theme.colors.danger },
  input: { minHeight: 52, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: theme.radius.small, paddingHorizontal: 14, color: theme.colors.text, fontSize: 15 },
  hint: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 18, marginTop: 7 },
  schedule: { marginTop: 24 },
  disabled: { opacity: 0.5 },
  testResult: { color: theme.colors.success, fontSize: 13, lineHeight: 19, marginTop: 10 },
  testError: { color: theme.colors.danger },
  optionsCard: { borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 16, marginTop: 24 },
  optionsTitle: { color: theme.colors.text, fontWeight: '700', marginBottom: 5 },
  switchRow: { minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  switchLabel: { flex: 1, paddingRight: 12, color: theme.colors.textSecondary, fontSize: 13, fontWeight: '600' },
  cancelButton: { minHeight: 46, alignItems: 'center', justifyContent: 'center', marginTop: 7 },
  cancelText: { color: '#64748b', fontWeight: '700' },
});
