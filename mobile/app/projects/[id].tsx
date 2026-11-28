import { router, useLocalSearchParams, useFocusEffect } from 'expo-router';
import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import { useCallback, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { archiveProject, BackupHistoryItem, getProjectHistory, ProjectHistory } from '@/services/projects';
import { apiUrl } from '@/services/api';
import { useSession } from '@/services/session';
import AppButton from '@/components/AppButton';
import { theme } from '@/theme';

function formatDate(value: string) {
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z');
  return Number.isNaN(date.valueOf()) ? value : date.toLocaleString();
}

function HistoryRow({ item, projectSlug, canDownload, renewAccessToken }: {
  item: BackupHistoryItem;
  projectSlug: string;
  canDownload: boolean;
  renewAccessToken: () => Promise<string>;
}) {
  const [downloading, setDownloading] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const success = item.resultado === 'ok';
  async function download() {
    setDownloading(true);
    setProgress(0);
    let file: File | undefined;
    try {
      const accessToken = await renewAccessToken();
      const name = projectSlug + '-backup-' + item.id + '.dump';
      file = await File.downloadFileAsync(
        apiUrl('/backups/' + item.id + '/download?format=dump'),
        new File(Paths.cache, name),
        {
          headers: { Authorization: 'Bearer ' + accessToken },
          idempotent: true,
          onProgress: ({ bytesWritten, totalBytes }) => setProgress(totalBytes > 0 ? Math.floor(bytesWritten / totalBytes * 100) : null),
        },
      );
      if (!await Sharing.isAvailableAsync()) throw new Error('No hay una opción para compartir archivos en este dispositivo.');
      await Sharing.shareAsync(file.uri, { mimeType: 'application/octet-stream', dialogTitle: 'Guardar copia de seguridad' });
    } catch (error) {
      Alert.alert('No se pudo entregar la copia', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      file?.delete();
      setDownloading(false);
      setProgress(null);
    }
  }
  return (
    <View style={styles.historyRow}>
      <View style={[styles.result, success ? styles.success : styles.failure]}>
        <Ionicons name={success ? 'checkmark' : 'close'} size={18} color={success ? theme.colors.success : theme.colors.danger} />
      </View>
      <View style={styles.historyInfo}>
        <Text style={styles.historyDate}>{formatDate(item.fecha)}</Text>
        <Text style={styles.historyDetail}>{item.detalle || (success ? 'Copia lista para guardar' : 'No se pudo completar esta copia')}</Text>
      </View>
      {canDownload && success && <Pressable disabled={downloading} onPress={() => void download()} style={styles.downloadButton}>
        {downloading ? <Text style={styles.downloadingText}>{progress === null ? '…' : progress + '%'}</Text> : <><Ionicons name="download-outline" size={15} color={theme.colors.primary} /><Text style={styles.downloadText}>Guardar</Text></>}
      </Pressable>}
    </View>
  );
}

export default function ProjectScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { request, renewAccessToken, user } = useSession();
  const [data, setData] = useState<ProjectHistory | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (pull = false) => {
    if (pull) setRefreshing(true);
    else setLoading(true);
    try {
      setData(await getProjectHistory(request, Number(id)));
    } catch (error) {
      Alert.alert('No se pudo cargar el historial', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [id, request]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  function confirmArchive() {
    if (!data) return;
    Alert.alert('Archivar proyecto', 'Se detendrán las copias programadas. El historial se conservará.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Archivar', style: 'destructive', onPress: () => {
        void archiveProject(request, Number(id)).then(() => router.replace('/(tabs)')).catch((error) => {
          Alert.alert('No se pudo archivar', error instanceof Error ? error.message : 'Intenta de nuevo.');
        });
      } },
    ]);
  }

  return (
    <SafeAreaView style={styles.safe}>
      {loading ? <ActivityIndicator style={styles.loading} color="#2563eb" /> : <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} />} contentContainerStyle={styles.content}>
        {data && <>
          <View style={styles.projectCard}>
            <View style={styles.provider}><Ionicons name={data.project.provider === 'supabase' ? 'cloud-outline' : 'server-outline'} size={15} color={theme.colors.white} /><Text style={styles.kicker}>{data.project.provider === 'supabase' ? 'SUPABASE' : 'POSTGRESQL'}</Text></View>
            <Text style={styles.title}>{data.project.nombre}</Text>
            {!!data.project.connection_info?.host && <Text style={styles.connection}>{data.project.connection_info.host}{data.project.connection_info.maintenance_db ? ` · ${data.project.connection_info.maintenance_db}` : ''}</Text>}
            {user?.rol === 'admin' && <View style={styles.projectActions}>
              <AppButton title="Editar conexión" icon="create-outline" variant="secondary" onPress={() => router.push({ pathname: '/projects/[id]/edit', params: { id: String(data.project.id) } })} />
              <Pressable accessibilityRole="button" onPress={confirmArchive} style={styles.archiveButton}><Ionicons name="archive-outline" size={17} color={theme.colors.white} /><Text style={styles.archiveText}>Archivar</Text></Pressable>
            </View>}
          </View>
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>Tus copias</Text>
            {!data.rows.length ? <View style={styles.empty}><Text style={styles.emptyTitle}>Todavía no hay copias</Text><Text style={styles.emptyText}>Cuando crees una copia, podrás verla y guardarla aquí.</Text></View> :
              data.rows.map((item) => <HistoryRow item={item} projectSlug={data.project.slug} canDownload={user?.rol === 'admin'} renewAccessToken={renewAccessToken} key={item.id} />)}
          </View>
        </>}
        <Pressable style={styles.refreshButton} onPress={() => void load(true)}><Ionicons name="refresh-outline" size={17} color={theme.colors.primary} /><Text style={styles.refreshText}>Actualizar</Text></Pressable>
      </ScrollView>}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: theme.spacing.lg, paddingBottom: 38 },
  loading: { flex: 1 },
  projectCard: { backgroundColor: theme.colors.primaryDark, borderRadius: theme.radius.large, padding: 21, ...theme.shadow.card },
  provider: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  kicker: { color: '#CDE8E5', fontSize: 11, letterSpacing: 1, fontWeight: '700' },
  title: { color: theme.colors.white, fontSize: 25, lineHeight: 31, fontWeight: '800', marginTop: 10 },
  connection: { color: '#D1E9E6', fontSize: 13, marginTop: 7 },
  projectActions: { gap: 9, marginTop: 18 },
  archiveButton: { minHeight: 48, flexDirection: 'row', gap: 8, paddingHorizontal: 14, borderRadius: theme.radius.medium, backgroundColor: 'rgba(255,255,255,0.15)', alignItems: 'center', justifyContent: 'center' },
  archiveText: { color: theme.colors.white, fontWeight: '700', fontSize: 14 },
  section: { marginTop: 28 },
  sectionTitle: { color: theme.colors.text, fontSize: 20, fontWeight: '700', marginBottom: 12 },
  historyRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 14, paddingHorizontal: 12, marginBottom: 9, backgroundColor: theme.colors.surface, borderRadius: theme.radius.medium, borderWidth: 1, borderColor: theme.colors.border },
  result: { width: 34, height: 34, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  success: { backgroundColor: theme.colors.successSoft },
  failure: { backgroundColor: theme.colors.dangerSoft },
  historyInfo: { flex: 1, marginLeft: 11 },
  historyDate: { color: theme.colors.text, fontSize: 13, fontWeight: '700' },
  historyDetail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 4 },
  downloadButton: { minHeight: 44, minWidth: 76, flexDirection: 'row', gap: 4, borderRadius: 12, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 9, marginLeft: 8 },
  downloadText: { color: theme.colors.primaryDark, fontSize: 12, fontWeight: '700' },
  downloadingText: { color: theme.colors.primaryDark, fontSize: 11, fontWeight: '700' },
  empty: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.medium, padding: 18, borderWidth: 1, borderColor: theme.colors.border },
  emptyTitle: { color: theme.colors.text, fontWeight: '700' },
  emptyText: { color: theme.colors.textSecondary, lineHeight: 20, marginTop: 6, fontSize: 13 },
  refreshButton: { minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, padding: 10 },
  refreshText: { color: theme.colors.primary, fontWeight: '700' },
});
