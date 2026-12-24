import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import { useFeedback } from '@/components/Feedback';
import { formatBytes, formatRelative } from '@/services/format';
import { friendlyBackupProblem, friendlyConnectionProblem, friendlyError } from '@/services/messages';
import { createAndUploadDeviceBackup } from '@/services/deviceBackup';
import { trackServerOperation } from '@/services/api';
import { loadDeviceCredentials } from '@/services/deviceCredentials';
import { BackupJob, ConnectionState, getBackupJob, getProjectConnection, Project, restoreProject, startBackup } from '@/services/projects';
import type { SessionRequest } from '@/services/session';
import { deleteItem, getItem, setItem } from '@/services/storage';
import { theme } from '@/theme';

type Props = {
  project: Project;
  storageNamespace: string;
  canStartBackup: boolean;
  request: SessionRequest;
  renewAccessToken: () => Promise<string>;
  onCompleted: () => void;
  archived?: boolean;
  /** Cambia cada vez que la lista se recarga, para volver a comprobar la conexión. */
  checkKey?: number;
};
const ACTIVE_JOB_KEY = (namespace: string, id: number) => `backup.job.${namespace}.${id}`;
const REQUEST_KEY = (namespace: string, id: number) => `backup.request.${namespace}.${id}`;
const DEVICE_REQUEST_KEY = (namespace: string, id: number) => `backup.device-request.${namespace}.${id}`;
const RUNNING = ['queued', 'running'];

type Status = { label: string; color: string; soft: string; icon: keyof typeof Ionicons.glyphMap };

type Connection = { state: ConnectionState | 'checking'; reason?: string };

// short: lo que cabe en la esquina de la tarjeta; label: lo que lee el lector de pantalla.
const CONNECTION_LOOK: Record<Connection['state'], { short: string; label: string; color: string; soft: string }> = {
  checking: { short: 'Comprobando', label: 'Comprobando la conexión', color: theme.colors.textMuted, soft: theme.colors.surfaceSoft },
  conectada: { short: 'Conectada', label: 'Conectada', color: theme.colors.success, soft: theme.colors.successSoft },
  desconectada: { short: 'Sin conexión', label: 'Sin conexión', color: theme.colors.danger, soft: theme.colors.dangerSoft },
  sin_comprobar: { short: 'Sin comprobar', label: 'No pudimos comprobar la conexión', color: theme.colors.textMuted, soft: theme.colors.surfaceSoft },
};

function statusFor(archived: boolean, busy: boolean, hasBackup: boolean): Status {
  if (archived) return { label: 'Archivada', color: theme.colors.textSecondary, soft: theme.colors.surfaceSoft, icon: 'archive-outline' };
  if (busy) return { label: 'Guardando copia', color: theme.colors.warning, soft: theme.colors.warningSoft, icon: 'sync-outline' };
  if (hasBackup) return { label: 'Protegida', color: theme.colors.success, soft: theme.colors.successSoft, icon: 'shield-checkmark' };
  return { label: 'Sin copias todavía', color: theme.colors.secondary, soft: theme.colors.accentSoft, icon: 'time-outline' };
}

export default function ProjectCard({ project, storageNamespace, canStartBackup, request, renewAccessToken, onCompleted, archived = false, checkKey = 0 }: Props) {
  const { notify } = useFeedback();
  const [job, setJob] = useState<BackupJob | null>(null);
  const [starting, setStarting] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [connection, setConnection] = useState<Connection>({ state: 'checking' });
  const [manualCheck, setManualCheck] = useState(0);

  const checkConnection = useCallback(async (isActive: () => boolean) => {
    setConnection({ state: 'checking' });
    try {
      const result = await getProjectConnection(request, project.id);
      if (!isActive()) return;
      setConnection({
        state: result.estado,
        reason: result.estado === 'desconectada' ? friendlyConnectionProblem(result.detalle) : undefined,
      });
    } catch {
      if (isActive()) setConnection({ state: 'sin_comprobar' });
    }
  }, [project.id, request]);

  useEffect(() => {
    if (archived) return;
    let active = true;
    void checkConnection(() => active);
    return () => { active = false; };
  }, [archived, checkConnection, checkKey, manualCheck]);

  useEffect(() => {
    let active = true;
    getItem(ACTIVE_JOB_KEY(storageNamespace, project.id)).then((id) => {
      if (active && id) setJob({ id, status: 'queued' });
    }).catch(() => {});
    return () => { active = false; };
  }, [project.id, storageNamespace]);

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
          await deleteItem(ACTIVE_JOB_KEY(storageNamespace, project.id));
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
  }, [job, notify, onCompleted, project.id, project.nombre, project.runner, request, storageNamespace]);

  async function runBackup() {
    setStarting(true);
    try {
      if (project.runner === 'device') {
        if (Platform.OS !== 'android') throw new Error('Esta copia solo se puede ejecutar desde Android.');
        await trackServerOperation(async () => {
          const credentials = await loadDeviceCredentials(storageNamespace, project.id);
          if (!credentials) throw new Error('Faltan las credenciales seguras de este teléfono. Abre Ajustes y vuelve a escribir la contraseña.');
          const storageKey = DEVICE_REQUEST_KEY(storageNamespace, project.id);
          let idempotencyKey = await getItem(storageKey);
          if (!idempotencyKey) {
            idempotencyKey = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
            await setItem(storageKey, idempotencyKey);
          }
          const token = await renewAccessToken();
          await createAndUploadDeviceBackup(project, credentials, token, storageNamespace, idempotencyKey);
          await deleteItem(storageKey);
        });
        notify('success', 'Copia guardada', `${project.nombre} ya tiene una copia nueva en Aegis.`);
        onCompleted();
        return;
      }
      let key = await getItem(REQUEST_KEY(storageNamespace, project.id));
      if (!key) {
        key = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
        await setItem(REQUEST_KEY(storageNamespace, project.id), key);
      }
      const created = await startBackup(request, project.id, key);
      await deleteItem(REQUEST_KEY(storageNamespace, project.id));
      await setItem(ACTIVE_JOB_KEY(storageNamespace, project.id), created.id);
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

  const look = CONNECTION_LOOK[connection.state];
  const openDetail = () => router.push({ pathname: '/projects/[id]', params: { id: String(project.id) } });
  const connectionLabel = archived ? '' : `${look.label}. `;

  return (
    <View style={[styles.card, archived && styles.archived]}>
      <View style={styles.head}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`${project.nombre}. ${connectionLabel}${status.label}. Ver detalles`}
          onPress={openDetail}
          style={({ pressed }) => [styles.identity, pressed && styles.pressed]}
        >
          <Text style={styles.name} numberOfLines={2}>{project.nombre}</Text>
        </Pressable>

        {!archived && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={connection.reason ? `${look.label}. ${connection.reason}` : look.label}
            accessibilityHint="Vuelve a comprobar la conexión"
            disabled={connection.state === 'checking'}
            hitSlop={8}
            onPress={() => setManualCheck((value) => value + 1)}
            style={({ pressed }) => [styles.connection, { backgroundColor: look.soft }, pressed && styles.pressed]}
          >
            {connection.state === 'checking'
              ? <ActivityIndicator size="small" color={look.color} style={styles.connectionSpinner} />
              : <View style={[styles.dot, { backgroundColor: look.color }]} />}
            <Text style={[styles.connectionText, { color: look.color }]}>{look.short}</Text>
          </Pressable>
        )}

        <Pressable accessibilityElementsHidden importantForAccessibility="no" onPress={openDetail} hitSlop={8} style={styles.chevron}>
          <Ionicons name="chevron-forward" size={20} color={theme.colors.textMuted} />
        </Pressable>
      </View>

      {connection.reason && !archived ? <Text style={styles.connectionReason} numberOfLines={2}>{connection.reason}</Text> : null}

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
  head: { minHeight: 48, flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  pressed: { opacity: 0.8 },
  identity: { flex: 1 },
  name: { color: theme.colors.text, fontSize: 17, fontWeight: '700' },
  connection: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 9, paddingVertical: 4, borderRadius: theme.radius.pill, marginTop: 1 },
  connectionSpinner: { transform: [{ scale: 0.6 }], width: 10, height: 10 },
  dot: { width: 7, height: 7, borderRadius: 4 },
  connectionText: { fontSize: 12, fontWeight: '700' },
  chevron: { paddingTop: 2 },
  connectionReason: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 8 },
  statusRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10, marginTop: 12, marginBottom: 14 },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 5, borderRadius: theme.radius.pill },
  pillText: { fontSize: 12, fontWeight: '700' },
  detail: { flex: 1, minWidth: 150, color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18 },
});
