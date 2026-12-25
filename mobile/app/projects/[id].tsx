import { Ionicons } from '@expo/vector-icons';
import { router, Stack, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { useFeedback } from '@/components/Feedback';
import Notice from '@/components/Notice';
import { ApiError } from '@/services/api';
import type { ConnectedServer } from '@/services/api';
import { BackupFormat, backupFileName, downloadBackup } from '@/services/downloads';
import { formatBytes, formatDateTime, formatRelative, providerName } from '@/services/format';
import { friendlyBackupProblem, friendlyError } from '@/services/messages';
import { archiveProject, BackupHistoryItem, getProjectHistory, ProjectHistory } from '@/services/projects';
import { describeSchedule } from '@/services/schedule';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

function HistoryRow({ item, projectSlug, canDownload, renewAccessToken, server }: {
  item: BackupHistoryItem;
  projectSlug: string;
  canDownload: boolean;
  renewAccessToken: () => Promise<string>;
  server: ConnectedServer;
}) {
  const { notify, choose } = useFeedback();
  const [downloading, setDownloading] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const success = item.resultado === 'ok';
  const size = formatBytes(item.tamaño_archivo);

  async function download() {
    const format = await choose<BackupFormat>({
      label: `Copia del ${formatDateTime(item.fecha)}`,
      title: '¿Cómo la quieres?',
      options: [
        {
          value: 'dump',
          tag: 'DUMP',
          label: 'Para recuperar tu base',
          description: 'La opción recomendada.',
        },
        {
          value: 'sql',
          tag: 'SQL',
          label: 'Para abrir y leer',
          description: 'Un archivo de texto con tus datos.',
        },
      ],
    });
    if (!format) return;
    setDownloading(true);
    setProgress(0);
    try {
      if (!server) throw new ApiError('Conecta primero con tu servidor de Aegis.', 0);
      const accessToken = await renewAccessToken();
      await downloadBackup({
        backupId: item.id,
        format,
        fileName: backupFileName(projectSlug, item.fecha, item.id, format),
        accessToken,
        server,
        onProgress: setProgress,
      });
    } catch (error) {
      const missingFormat = error instanceof ApiError && error.status === 404;
      notify(
        'danger',
        'No pudimos descargar la copia',
        missingFormat
          ? 'Esta copia no está disponible así. Prueba con la otra opción.'
          : friendlyError(error),
      );
    } finally {
      setDownloading(false);
      setProgress(null);
    }
  }

  return (
    <View style={styles.historyRow}>
      <View style={[styles.result, { backgroundColor: success ? theme.colors.successSoft : theme.colors.dangerSoft }]}>
        <Ionicons name={success ? 'checkmark' : 'close'} size={18} color={success ? theme.colors.success : theme.colors.danger} />
      </View>
      <View style={styles.historyInfo}>
        <Text style={styles.historyTitle}>{success ? 'Copia guardada' : 'La copia falló'}</Text>
        <Text style={styles.historyDetail}>
          {formatDateTime(item.fecha)}{success && size ? `, ${size}` : ''}
        </Text>
        {!success && <Text style={styles.historyProblem}>{friendlyBackupProblem(item.detalle)}</Text>}
      </View>
      {canDownload && success && (
        <Pressable
          disabled={downloading}
          onPress={() => void download()}
          accessibilityRole="button"
          accessibilityLabel={`Descargar la copia del ${formatDateTime(item.fecha)}`}
          hitSlop={6}
          style={({ pressed }) => [styles.downloadButton, pressed && styles.downloadPressed]}
        >
          {downloading
            ? <Text style={styles.downloadText}>{progress === null ? '…' : `${progress}%`}</Text>
            : <Ionicons name="arrow-down" size={22} color={theme.colors.secondary} />}
        </Pressable>
      )}
    </View>
  );
}

function InfoRow({ icon, label, value }: { icon: keyof typeof Ionicons.glyphMap; label: string; value: string }) {
  return (
    <View style={styles.infoRow}>
      <Ionicons name={icon} size={18} color={theme.colors.textMuted} />
      <Text style={styles.infoLabel}>{label}</Text>
      <Text style={styles.infoValue} numberOfLines={2}>{value}</Text>
    </View>
  );
}

export default function ProjectScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { request, renewAccessToken, user, server } = useSession();
  const { confirm, notify } = useFeedback();
  const isAdmin = user?.rol === 'admin';
  const [data, setData] = useState<ProjectHistory | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (pull = false) => {
    if (pull) setRefreshing(true);
    else setLoading(true);
    try {
      setData(await getProjectHistory(request, Number(id)));
      setError('');
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos cargar esta base.'));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [id, request]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  async function confirmArchive() {
    if (!data) return;
    const ok = await confirm({
      title: `¿Archivar ${data.project.nombre}?`,
      message: 'Dejará de hacer copias automáticas y saldrá de tu lista. Las copias que ya tienes se conservan y puedes volver a activarla cuando quieras.',
      confirmLabel: 'Archivar',
      destructive: true,
      icon: 'archive-outline',
    });
    if (!ok) return;
    try {
      await archiveProject(request, Number(id));
      notify('success', 'Base archivada', 'La encontrarás en «Archivadas» en tu inicio.');
      router.replace('/(tabs)');
    } catch (cause) {
      notify('danger', 'No pudimos archivarla', friendlyError(cause));
    }
  }

  if (loading) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;

  const project = data?.project;
  const successful = data?.rows.filter((row) => row.resultado === 'ok') ?? [];
  const lastSuccess = successful[0]?.fecha;
  const location = project?.connection_info?.host
    ? `${project.connection_info.maintenance_db || ''}${project.connection_info.maintenance_db ? ' en ' : ''}${project.connection_info.host}`
    : project?.provider === 'supabase' ? 'Administrada por Supabase' : '';

  return (
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <Stack.Screen options={{ title: project?.nombre ?? '' }} />
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} tintColor={theme.colors.secondary} colors={[theme.colors.primary]} progressBackgroundColor={theme.colors.surface} />}
      >
        <View style={styles.column}>
          {error ? (
            <Notice tone="danger" title="No pudimos cargar esta base" message={error}>
              <View style={styles.retry}><AppButton title="Reintentar" icon="refresh" variant="secondary" size="compact" onPress={() => void load()} /></View>
            </Notice>
          ) : project && data && (
            <>
              <View style={styles.header}>
                <Text style={styles.provider}>{providerName(project.provider)}</Text>
                <Text style={styles.title}>{project.nombre}</Text>
                <View style={[styles.pill, { backgroundColor: lastSuccess ? theme.colors.successSoft : theme.colors.accentSoft }]}>
                  <Ionicons name={lastSuccess ? 'shield-checkmark' : 'time-outline'} size={14} color={lastSuccess ? theme.colors.success : theme.colors.secondary} />
                  <Text style={[styles.pillText, { color: lastSuccess ? theme.colors.success : theme.colors.secondary }]}>
                    {lastSuccess ? `Última copia ${formatRelative(lastSuccess)}` : 'Todavía sin copias'}
                  </Text>
                </View>
              </View>

              {project.runner === 'device' && (
                <View style={styles.migrationNotice}>
                  <Notice
                    tone="warning"
                    icon="server-outline"
                    title="Migración pendiente a Aegis"
                    message={isAdmin
                      ? 'Este proyecto aún conserva el ejecutor antiguo de Android. Para volver a hacer copias, abre Ajustes y transfiere la contraseña a tu servidor Aegis.'
                      : 'Este proyecto debe migrarse al servidor Aegis por una persona administradora antes de volver a hacer copias.'}
                  />
                </View>
              )}

              <View style={styles.infoCard}>
                {!!location && <InfoRow icon="server-outline" label="Ubicación" value={location} />}
                {project.runner === 'device' && <InfoRow icon="server-outline" label="Ejecutor" value="Migración pendiente" />}
                <InfoRow icon="calendar-outline" label="Copias automáticas" value={project.activo ? describeSchedule(project.schedule) : 'En pausa'} />
                <InfoRow icon="albums-outline" label="Copias guardadas" value={String(successful.length)} />
              </View>

              {isAdmin && (
                <View style={styles.actions}>
                  <View style={styles.action}>
                    <AppButton title={project.runner === 'device' ? 'Migrar a Aegis' : 'Ajustes'} icon={project.runner === 'device' ? 'server-outline' : 'settings-outline'} variant="secondary" size="compact" onPress={() => router.push({ pathname: '/projects/[id]/edit', params: { id: String(project.id) } })} />
                  </View>
                  <View style={styles.action}>
                    <AppButton title="Archivar" icon="archive-outline" variant="quiet" size="compact" onPress={() => void confirmArchive()} />
                  </View>
                </View>
              )}

              <Text style={styles.sectionTitle}>Historial de copias</Text>
              {!data.rows.length ? (
                <View style={styles.empty}>
                  <Ionicons name="time-outline" size={26} color={theme.colors.textMuted} />
                  <Text style={styles.emptyTitle}>Todavía no hay copias</Text>
                  <Text style={styles.emptyText}>Cuando se guarde la primera, aparecerá aquí y podrás descargarla.</Text>
                </View>
              ) : (
                <View style={styles.history}>
                  {data.rows.map((item) => (
                    server ? <HistoryRow item={item} projectSlug={data.project.slug} canDownload={isAdmin} renewAccessToken={renewAccessToken} server={server} key={item.id} /> : null
                  ))}
                </View>
              )}
            </>
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 6, paddingBottom: 40 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  migrationNotice: { marginBottom: 16 },
  retry: { marginTop: 12, alignSelf: 'flex-start' },
  header: { marginBottom: 18 },
  provider: { color: theme.colors.secondary, fontSize: 13, fontWeight: '600' },
  title: { color: theme.colors.text, ...theme.type.display, marginTop: 4 },
  pill: { flexDirection: 'row', alignSelf: 'flex-start', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 6, borderRadius: theme.radius.pill, marginTop: 12 },
  pillText: { fontSize: 13, fontWeight: '600' },
  infoCard: { borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, paddingHorizontal: 16, paddingVertical: 6 },
  infoRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 11 },
  infoLabel: { color: theme.colors.textSecondary, fontSize: 14 },
  infoValue: { flex: 1, color: theme.colors.text, fontSize: 14, fontWeight: '600', textAlign: 'right' },
  actions: { flexDirection: 'row', gap: 10, marginTop: 14 },
  action: { flex: 1 },
  sectionTitle: { color: theme.colors.text, ...theme.type.heading, fontSize: 19, marginTop: 30, marginBottom: 12 },
  history: { borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, overflow: 'hidden' },
  historyRow: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderBottomWidth: 1, borderBottomColor: theme.colors.border },
  result: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  historyInfo: { flex: 1 },
  historyTitle: { color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  historyDetail: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 2 },
  historyProblem: { color: theme.colors.danger, fontSize: 13, lineHeight: 18, marginTop: 4 },
  downloadButton: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  downloadPressed: { backgroundColor: theme.colors.primarySoft },
  downloadText: { color: theme.colors.secondary, fontSize: 12, fontWeight: '700' },
  empty: { alignItems: 'center', padding: 28, borderRadius: theme.radius.large, borderWidth: 1, borderStyle: 'dashed', borderColor: theme.colors.borderStrong },
  emptyTitle: { color: theme.colors.text, ...theme.type.heading, marginTop: 10 },
  emptyText: { color: theme.colors.textSecondary, ...theme.type.small, textAlign: 'center', marginTop: 4 },
});
