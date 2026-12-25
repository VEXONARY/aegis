import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import BackupSchedulePicker from '@/components/BackupSchedulePicker';
import ConnectionCheck, { ConnectionCheckResult } from '@/components/ConnectionCheck';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import Notice from '@/components/Notice';
import { RestoreOptions } from '@/components/SwitchRow';
import PostgresConnectionForm, { ConnectionErrors, defaultPostgresConnectionFields, validateConnection } from '@/components/PostgresConnectionForm';
import { friendlyError } from '@/services/messages';
import { createPostgresProject, testPostgresConnection } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function NewProjectScreen() {
  const { ready, user, request } = useSession();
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

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  function checkConnectionFields() {
    const found = validateConnection(connection);
    setErrors(found);
    return Object.keys(found).length === 0;
  }

  async function testConnection() {
    if (!checkConnectionFields()) return;
    setTesting(true);
    setResult(null);
    try {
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
        runner: 'server',
      });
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

            <FormSection step={2} title="Conexión a PostgreSQL" subtitle="El servidor Aegis se conectará a la base, ejecutará las copias y las guardará cifradas.">
              <PostgresConnectionForm value={connection} errors={errors} onChange={(next) => { setConnection(next); setResult(null); setErrors({}); }} />
              <ConnectionCheck result={result} testing={testing} onTest={() => void testConnection()} />
            </FormSection>

            <FormSection step={3} title="¿Cada cuánto copiar?">
              <BackupSchedulePicker value={schedule} onChange={setSchedule} />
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
});
