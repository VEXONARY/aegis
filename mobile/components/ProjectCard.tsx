import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import { getBackupJob, Project, restoreProject, startBackup, BackupJob } from '@/services/projects';
import type { SessionRequest } from '@/services/session';
import { deleteItem, getItem, setItem } from '@/services/storage';
import { theme } from '@/theme';

type Props = { project: Project; canStartBackup: boolean; request: SessionRequest; onCompleted: () => void; archived?: boolean };
const ACTIVE_JOB_KEY = (id: number) => 'backup.job.' + id;
const REQUEST_KEY = (id: number) => 'backup.request.' + id;

function jobLabel(status?: string) {
  return ({ queued: 'Preparando copia', running: 'Creando copia…', completed: 'Copia lista', failed: 'No se completó', interrupted: 'Se detuvo' } as Record<string, string>)[status || ''] || '';
}

function backupDate(value?: string | null) {
  if (!value) return null;
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z');
  if (Number.isNaN(date.valueOf())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

export default function ProjectCard({ project, canStartBackup, request, onCompleted, archived = false }: Props) {
  const [job, setJob] = useState<BackupJob | null>(null);
  const [starting, setStarting] = useState(false);
  const [restoring, setRestoring] = useState(false);

  useEffect(() => {
    let active = true;
    getItem(ACTIVE_JOB_KEY(project.id)).then((id) => {
      if (active && id) setJob({ id, status: 'queued' });
    }).catch(() => {});
    return () => { active = false; };
  }, [project.id]);

  useEffect(() => {
    if (!job || !['queued', 'running'].includes(job.status)) return;
    let active = true;
    let polling = false;
    const timer = setInterval(async () => {
      if (polling) return;
      polling = true;
      try {
        const current = await getBackupJob(request, job.id);
        if (!active) return;
        setJob(current);
        if (!['queued', 'running'].includes(current.status)) {
          await deleteItem(ACTIVE_JOB_KEY(project.id));
          Alert.alert(
            current.status === 'completed' ? 'Copia lista' : 'No se pudo completar',
            current.status === 'completed' ? `Ya guardamos una copia de ${project.nombre}.` : (current.detail || jobLabel(current.status)),
          );
          onCompleted();
        }
      } catch {
        // Resume polling when connectivity returns.
      } finally {
        polling = false;
      }
    }, 2500);
    return () => { active = false; clearInterval(timer); };
  }, [job, onCompleted, project.id, project.nombre, request]);

  async function runBackup() {
    setStarting(true);
    try {
      let key = await getItem(REQUEST_KEY(project.id));
      if (!key) {
        key = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
        await setItem(REQUEST_KEY(project.id), key);
      }
      const created = await startBackup(request, project.id, key);
      await deleteItem(REQUEST_KEY(project.id));
      await setItem(ACTIVE_JOB_KEY(project.id), created.id);
      setJob(created);
    } catch (error) {
      Alert.alert('No pudimos iniciar la copia', error instanceof Error ? error.message : 'Inténtalo de nuevo.');
    } finally {
      setStarting(false);
    }
  }

  async function runRestore() {
    setRestoring(true);
    try {
      await restoreProject(request, project.id);
      Alert.alert('Base reactivada', `${project.nombre} volvió a estar disponible.`);
      onCompleted();
    } catch (error) {
      Alert.alert('No se pudo reactivar', error instanceof Error ? error.message : 'Inténtalo de nuevo.');
    } finally {
      setRestoring(false);
    }
  }

  const busy = starting || Boolean(job && ['queued', 'running'].includes(job.status));
  const lastBackup = backupDate(project.ultimo_backup);
  const backupCopy = busy ? jobLabel(job?.status) || 'Preparando copia…' : lastBackup ? `Última copia · ${lastBackup}` : 'Aún no has creado una copia';

  return (
    <View style={styles.card}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Abrir detalles de ${project.nombre}`}
        android_ripple={{ color: theme.colors.primarySoft }}
        onPress={() => router.push({ pathname: '/projects/[id]', params: { id: String(project.id) } })}
        style={({ pressed }) => [styles.head, pressed && styles.pressed]}
      >
        <View style={[styles.glyph, archived && styles.glyphArchived]}>
          <Ionicons name={project.provider === 'supabase' ? 'cloud-outline' : 'server-outline'} size={21} color={archived ? theme.colors.textMuted : theme.colors.primary} />
        </View>
        <View style={styles.identity}>
          <Text style={styles.name} numberOfLines={1}>{project.nombre}</Text>
          <Text style={styles.meta}>{project.provider === 'supabase' ? 'Supabase' : 'PostgreSQL'}{project.account_nombre ? ` · ${project.account_nombre}` : ''}</Text>
        </View>
        <Ionicons name="chevron-forward" size={19} color={theme.colors.textMuted} />
      </Pressable>

      <View style={styles.backupRow}>
        <View style={[styles.backupIcon, busy && styles.backupIconBusy, !lastBackup && !busy && styles.backupIconEmpty]}>
          {busy ? <ActivityIndicator size="small" color={theme.colors.warning} /> : (
            <Ionicons name={lastBackup ? 'checkmark' : 'time-outline'} size={16} color={lastBackup ? theme.colors.success : theme.colors.textMuted} />
          )}
        </View>
        <View style={styles.backupCopy}>
          <Text style={styles.backupTitle}>{busy ? 'Copia en curso' : lastBackup ? 'Todo listo' : 'Primera copia pendiente'}</Text>
          <Text style={styles.backupDetail} numberOfLines={2}>{backupCopy}</Text>
        </View>
      </View>

      {archived ? (
        <AppButton title="Volver a activar" icon="refresh-outline" variant="secondary" loading={restoring} onPress={() => void runRestore()} />
      ) : canStartBackup && (
        <AppButton
          title={busy ? jobLabel(job?.status) || 'Preparando copia…' : 'Crear una copia ahora'}
          icon={busy ? undefined : 'cloud-upload-outline'}
          variant={lastBackup ? 'secondary' : 'primary'}
          disabled={busy}
          loading={starting}
          onPress={() => void runBackup()}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 15, marginBottom: 13, borderWidth: 1, borderColor: theme.colors.border, ...theme.shadow.card },
  head: { minHeight: 56, flexDirection: 'row', alignItems: 'center', paddingBottom: 12 },
  pressed: { opacity: 0.84 },
  glyph: { width: 46, height: 46, borderRadius: 16, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  glyphArchived: { backgroundColor: '#EEF1F2' },
  identity: { flex: 1, marginHorizontal: 12 },
  name: { color: theme.colors.text, fontSize: 16, fontWeight: '700' },
  meta: { color: theme.colors.textSecondary, fontSize: 12, marginTop: 4 },
  backupRow: { minHeight: 63, flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1, borderTopColor: theme.colors.border, paddingVertical: 11 },
  backupIcon: { width: 32, height: 32, borderRadius: 11, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.successSoft },
  backupIconBusy: { backgroundColor: theme.colors.warningSoft },
  backupIconEmpty: { backgroundColor: '#F0F3F4' },
  backupCopy: { flex: 1 },
  backupTitle: { color: theme.colors.text, fontSize: 13, fontWeight: '700' },
  backupDetail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 3 },
});
