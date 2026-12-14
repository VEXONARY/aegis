import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import { useFeedback } from '@/components/Feedback';
import { formatBytes, formatRelative, providerName } from '@/services/format';
import { friendlyBackupProblem, friendlyError } from '@/services/messages';
import { BackupJob, getBackupJob, Project, restoreProject, startBackup } from '@/services/projects';
import type { SessionRequest } from '@/services/session';
import { deleteItem, getItem, setItem } from '@/services/storage';
import { theme } from '@/theme';

type Props = { project: Project; canStartBackup: boolean; request: SessionRequest; onCompleted: () => void; archived?: boolean };
const ACTIVE_JOB_KEY = (id: number) => 'backup.job.' + id;
const REQUEST_KEY = (id: number) => 'backup.request.' + id;
const RUNNING = ['queued', 'running'];

type Status = { label: string; color: string; soft: string; icon: keyof typeof Ionicons.glyphMap };

function statusFor(archived: boolean, busy: boolean, hasBackup: boolean): Status {
  if (archived) return { label: 'Archivada', color: theme.colors.textSecondary, soft: theme.colors.surfaceSoft, icon: 'archive-outline' };
  if (busy) return { label: 'Guardando copia', color: theme.colors.warning, soft: theme.colors.warningSoft, icon: 'sync-outline' };
  if (hasBackup) return { label: 'Protegida', color: theme.colors.success, soft: theme.colors.successSoft, icon: 'shield-checkmark' };
  return { label: 'Sin copias todavía', color: theme.colors.secondary, soft: theme.colors.accentSoft, icon: 'time-outline' };
}

export default function ProjectCard({ project, canStartBackup, request, onCompleted, archived = false }: Props) {
  const { notify } = useFeedback();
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
    if (!job || !RUNNING.includes(job.status)) return;
    let active = true;
    let polling = false;
    const timer = setInterval(async () => {
      if (polling) return;
      polling = true;
      try {
        const current = await getBackupJob(request, job.id);
        if (!active) return;
        setJob(current);
        if (!RUNNING.includes(current.status)) {
          await deleteItem(ACTIVE_JOB_KEY(project.id));
          if (current.status === 'completed') notify('success', 'Copia guardada', `${project.nombre} ya tiene una copia nueva.`);
          else notify('danger', `No se pudo copiar ${project.nombre}`, friendlyBackupProblem(current.detail));
          onCompleted();
        }
      } catch {
        // Se vuelve a intentar en el siguiente ciclo cuando regrese la conexión.
      } finally {
        polling = false;
      }
    }, 2500);
    return () => { active = false; clearInterval(timer); };
  }, [job, notify, onCompleted, project.id, project.nombre, request]);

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
      notify('info', 'Copia en marcha', 'Puedes seguir usando la app. Te avisaremos cuando termine.');
    } catch (error) {
      notify('danger', 'No pudimos empezar la copia', friendlyError(error));
    } finally {
      setStarting(false);
    }
  }

  async function runRestore() {
    setRestoring(true);
    try {
      await restoreProject(request, project.id);
      notify('success', 'Base activada de nuevo', `${project.nombre} vuelve a estar en tu lista.`);
      onCompleted();
    } catch (error) {
      notify('danger', 'No pudimos activarla', friendlyError(error));
    } finally {
      setRestoring(false);
    }
  }

  const busy = starting || Boolean(job && RUNNING.includes(job.status));
  const hasBackup = Boolean(project.ultimo_backup);
  const status = statusFor(archived, busy, hasBackup);
  const size = formatBytes(project.tamaño_archivo);
  const detail = busy
    ? 'Esto puede tardar unos minutos.'
    : hasBackup
      ? `Última copia ${formatRelative(project.ultimo_backup)}${size ? `, ${size}` : ''}`
      : archived
        ? 'No tiene copias guardadas.'
        : 'Haz la primera para tenerla a salvo.';

  return (
    <View style={[styles.card, archived && styles.archived]}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`${project.nombre}. ${status.label}. Ver detalles`}
        android_ripple={{ color: theme.colors.primarySoft }}
        onPress={() => router.push({ pathname: '/projects/[id]', params: { id: String(project.id) } })}
        style={({ pressed }) => [styles.head, pressed && styles.pressed]}
      >
        <View style={styles.identity}>
          <Text style={styles.name} numberOfLines={1}>{project.nombre}</Text>
          <Text style={styles.meta} numberOfLines={1}>{providerName(project.provider)}{project.account_nombre ? ` en ${project.account_nombre}` : ''}</Text>
        </View>
        <Ionicons name="chevron-forward" size={20} color={theme.colors.textMuted} />
      </Pressable>

      <View style={styles.statusRow}>
        <View style={[styles.pill, { backgroundColor: status.soft }]}>
          {busy ? <ActivityIndicator size="small" color={status.color} /> : <Ionicons name={status.icon} size={14} color={status.color} />}
          <Text style={[styles.pillText, { color: status.color }]}>{status.label}</Text>
        </View>
        <Text style={styles.detail} numberOfLines={2}>{detail}</Text>
      </View>

      {archived ? (
        <AppButton title="Volver a activar" icon="refresh-outline" variant="secondary" size="compact" loading={restoring} loadingTitle="Activando…" onPress={() => void runRestore()} />
      ) : canStartBackup && (
        <AppButton
          title="Hacer una copia ahora"
          loadingTitle="Guardando copia…"
          icon="cloud-upload-outline"
          variant={hasBackup ? 'secondary' : 'primary'}
          size="compact"
          loading={busy}
          onPress={() => void runBackup()}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: theme.colors.border },
  archived: { opacity: 0.85 },
  head: { minHeight: 48, flexDirection: 'row', alignItems: 'center' },
  pressed: { opacity: 0.8 },
  identity: { flex: 1, marginRight: 10 },
  name: { color: theme.colors.text, fontSize: 17, fontWeight: '700' },
  meta: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 3 },
  statusRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginTop: 12, marginBottom: 14 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 5, borderRadius: theme.radius.pill },
  pillText: { fontSize: 12, fontWeight: '700' },
  detail: { flex: 1, minWidth: 150, color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18 },
});
