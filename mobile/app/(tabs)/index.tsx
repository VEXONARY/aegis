import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Image, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { BrandMark } from '@/components/Brand';
import Notice from '@/components/Notice';
import ProjectCard from '@/components/ProjectCard';
import { friendlyError } from '@/services/messages';
import { listProjects, Project } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const mark = require('@/assets/aegis.png');

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Buenos días';
  if (hour < 19) return 'Buenas tardes';
  return 'Buenas noches';
}

function plural(count: number, one: string, many: string) {
  return `${count} ${count === 1 ? one : many}`;
}

function StatusPanel({ projects, canAdd }: { projects: Project[]; canAdd: boolean }) {
  const total = projects.length;
  const protectedCount = projects.filter((project) => Boolean(project.ultimo_backup)).length;
  const missing = total - protectedCount;
  const title = !total
    ? 'Aún no proteges ninguna base'
    : missing === 0
      ? total === 1 ? 'Tu base está protegida' : `Tus ${total} bases están protegidas`
      : `${protectedCount} de ${total} bases tienen copia`;
  const text = !total
    ? 'Conecta una base de datos y Aegis guardará copias de seguridad para que no pierdas información.'
    : missing === 0
      ? 'Todas tienen al menos una copia guardada. Revisa cada una para ver su historial.'
      : `${plural(missing, 'base aún no tiene', 'bases aún no tienen')} copia. Haz una desde su tarjeta.`;
  return (
    <View style={styles.panel}>
      <Image source={mark} style={styles.panelMark} resizeMode="contain" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" />
      <Text style={styles.panelTitle}>{title}</Text>
      <Text style={styles.panelText}>{text}</Text>
      {total > 0 && (
        <View style={styles.meter} accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: total, now: protectedCount }} accessibilityLabel="Bases con copia">
          <View style={[styles.meterFill, { width: `${Math.round((protectedCount / total) * 100)}%` }]} />
        </View>
      )}
      {!total && canAdd && (
        <View style={styles.panelAction}>
          <AppButton title="Conectar mi primera base" icon="add" onPress={() => router.push('/(tabs)/connect')} />
        </View>
      )}
    </View>
  );
}

export default function HomeScreen() {
  const { user, request } = useSession();
  const isAdmin = user?.rol === 'admin';
  const [projects, setProjects] = useState<Project[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [checkKey, setCheckKey] = useState(0);

  const load = useCallback(async (pull = false) => {
    if (pull) setRefreshing(true);
    else setLoading(true);
    try {
      setProjects(await listProjects(request, showArchived ? 'eliminados' : 'activos'));
      setCheckKey((value) => value + 1);
      setError('');
    } catch (cause) {
      setError(friendlyError(cause, 'No pudimos cargar tus bases.'));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [request, showArchived]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} tintColor={theme.colors.secondary} colors={[theme.colors.primary]} progressBackgroundColor={theme.colors.surface} />}
      >
        <View style={styles.column}>
          <View style={styles.topRow}>
            <BrandMark size={34} />
            <View style={styles.greetingBlock}>
              <Text style={styles.greeting}>{greeting()}</Text>
              <Text style={styles.name} numberOfLines={1}>{user?.username ?? ''}</Text>
            </View>
            <Pressable
              onPress={() => void load(true)}
              accessibilityRole="button"
              accessibilityLabel="Actualizar"
              style={({ pressed }) => [styles.iconButton, pressed && styles.pressed]}
              hitSlop={4}
            >
              <Ionicons name="refresh" size={20} color={theme.colors.secondary} />
            </Pressable>
          </View>

          {!showArchived && !loading && !error && <StatusPanel projects={projects} canAdd={isAdmin} />}

          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>{showArchived ? 'Bases archivadas' : 'Tus bases'}</Text>
            {isAdmin && (
              <View style={styles.segment} accessibilityRole="tablist">
                {[{ key: false, label: 'Activas' }, { key: true, label: 'Archivadas' }].map((option) => {
                  const active = showArchived === option.key;
                  return (
                    <Pressable
                      key={option.label}
                      accessibilityRole="tab"
                      accessibilityState={{ selected: active }}
                      onPress={() => setShowArchived(option.key)}
                      style={[styles.segmentButton, active && styles.segmentActive]}
                    >
                      <Text style={[styles.segmentText, active && styles.segmentTextActive]}>{option.label}</Text>
                    </Pressable>
                  );
                })}
              </View>
            )}
          </View>

          {loading ? <ActivityIndicator style={styles.loading} color={theme.colors.secondary} /> : error ? (
            <Notice tone="danger" title="No pudimos cargar tus bases" message={error}>
              <View style={styles.retry}><AppButton title="Reintentar" icon="refresh" variant="secondary" size="compact" onPress={() => void load()} /></View>
            </Notice>
          ) : (
            <View>
              {projects.map((project) => (
                <ProjectCard
                  key={project.id}
                  project={project}
                  archived={showArchived}
                  canStartBackup={isAdmin && !showArchived}
                  request={request}
                  onCompleted={() => void load(true)}
                  checkKey={checkKey}
                />
              ))}
              {!projects.length && (
                <View style={styles.empty}>
                  <Ionicons name={showArchived ? 'archive-outline' : 'server-outline'} size={28} color={theme.colors.textMuted} />
                  <Text style={styles.emptyTitle}>{showArchived ? 'No tienes bases archivadas' : 'Todavía no hay bases aquí'}</Text>
                  <Text style={styles.emptyText}>
                    {showArchived
                      ? 'Cuando archives una base aparecerá aquí, y podrás volver a activarla cuando quieras.'
                      : isAdmin
                        ? 'Usa la pestaña Agregar para conectar una. Te guiamos paso a paso.'
                        : 'Cuando te den acceso a una base, aparecerá aquí.'}
                  </Text>
                </View>
              )}
            </View>
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { paddingHorizontal: 20, paddingTop: 10, paddingBottom: 34 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  topRow: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 20 },
  greetingBlock: { flex: 1 },
  greeting: { color: theme.colors.textSecondary, fontSize: 13 },
  name: { color: theme.colors.text, fontSize: 19, fontWeight: '700', marginTop: 1 },
  iconButton: { width: 44, height: 44, borderRadius: 14, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  pressed: { opacity: 0.75 },
  panel: {
    overflow: 'hidden',
    padding: 22,
    borderRadius: theme.radius.large,
    backgroundColor: theme.colors.darkAccent,
    borderWidth: 1,
    borderColor: theme.colors.primary,
  },
  panelMark: { position: 'absolute', width: 190, height: 190, right: -46, top: -36, opacity: 0.32 },
  panelTitle: { color: theme.colors.white, ...theme.type.title, fontSize: 24, lineHeight: 30, maxWidth: '82%' },
  panelText: { color: theme.colors.text, ...theme.type.small, fontSize: 14, lineHeight: 21, marginTop: 8, maxWidth: '88%' },
  meter: { height: 8, borderRadius: 4, backgroundColor: 'rgba(11, 6, 20, 0.45)', marginTop: 18, overflow: 'hidden' },
  meterFill: { height: 8, borderRadius: 4, backgroundColor: theme.colors.secondary },
  panelAction: { marginTop: 18 },
  sectionHeader: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between', marginTop: 28, marginBottom: 14 },
  sectionTitle: { color: theme.colors.text, ...theme.type.heading, fontSize: 19 },
  segment: { flexDirection: 'row', padding: 3, borderRadius: theme.radius.small, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  segmentButton: { minHeight: 36, paddingHorizontal: 12, borderRadius: 9, alignItems: 'center', justifyContent: 'center' },
  segmentActive: { backgroundColor: theme.colors.primarySoft },
  segmentText: { color: theme.colors.textMuted, fontSize: 13, fontWeight: '600' },
  segmentTextActive: { color: theme.colors.secondary },
  loading: { marginTop: 40 },
  retry: { marginTop: 12, alignSelf: 'flex-start' },
  empty: { alignItems: 'center', paddingVertical: 34, paddingHorizontal: 22, borderRadius: theme.radius.large, borderWidth: 1, borderStyle: 'dashed', borderColor: theme.colors.borderStrong },
  emptyTitle: { color: theme.colors.text, ...theme.type.heading, marginTop: 12, textAlign: 'center' },
  emptyText: { color: theme.colors.textSecondary, ...theme.type.small, fontSize: 14, lineHeight: 20, marginTop: 6, textAlign: 'center', maxWidth: 360 },
});
