import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, router } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import ProjectCard from '@/components/ProjectCard';
import { listProjects, Project } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Buenos días';
  if (hour < 19) return 'Buenas tardes';
  return 'Buenas noches';
}

export default function HomeScreen() {
  const { user, request } = useSession();
  const [projects, setProjects] = useState<Project[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async (pull = false) => {
    if (pull) setRefreshing(true);
    else setLoading(true);
    try {
      setProjects(await listProjects(request, showArchived ? 'eliminados' : 'activos'));
    } catch (error) {
      Alert.alert('No pudimos actualizar tus bases', error instanceof Error ? error.message : 'Inténtalo de nuevo en un momento.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [request, showArchived]);

  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const backedUpCount = projects.filter((project) => Boolean(project.ultimo_backup)).length;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <StatusBar style="dark" />
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void load(true)} tintColor={theme.colors.primary} />}
      >
        <View style={styles.topRow}>
          <View style={styles.greetingBlock}>
            <Text style={styles.greeting}>{greeting()},</Text>
            <Text style={styles.name} numberOfLines={1}>{user?.username || 'bienvenido'}</Text>
          </View>
          <View style={styles.brandMark}>
            <Ionicons name="shield-checkmark" size={23} color={theme.colors.primary} />
          </View>
        </View>

        <View style={styles.hero}>
          <View style={styles.heroTop}>
            <View style={styles.heroIcon}><Ionicons name="cloud-done-outline" size={23} color={theme.colors.white} /></View>
            <Text style={styles.heroEyebrow}>TU ESPACIO DE COPIAS</Text>
          </View>
          <Text style={styles.heroTitle}>{projects.length ? 'Tus bases, bajo control' : 'Tus copias, sin complicaciones'}</Text>
          <Text style={styles.heroText}>
            {projects.length
              ? showArchived
                ? `Tienes ${projects.length} ${projects.length === 1 ? 'base archivada' : 'bases archivadas'} en tu espacio.`
                : `Tienes ${projects.length} ${projects.length === 1 ? 'base conectada' : 'bases conectadas'} en tu espacio.`
              : 'Conecta tu primera base de datos y crea una copia cuando la necesites.'}
          </Text>
          {user?.rol === 'admin' && (
            <AppButton title="Agregar una base" icon="add" variant="secondary" onPress={() => router.push('/(tabs)/connect')} />
          )}
          <View style={styles.heroStats}>
            <View style={styles.stat}>
              <Text style={styles.statValue}>{projects.length}</Text>
              <Text style={styles.statLabel}>bases conectadas</Text>
            </View>
            <View style={styles.statDivider} />
            <View style={styles.stat}>
              <Text style={styles.statValue}>{backedUpCount}</Text>
              <Text style={styles.statLabel}>con copia previa</Text>
            </View>
          </View>
        </View>

        <View style={styles.sectionHeader}>
          <View>
            <Text style={styles.sectionTitle}>{showArchived ? 'Bases archivadas' : 'Tus bases de datos'}</Text>
            <Text style={styles.sectionSubtitle}>{showArchived ? 'Puedes volver a activarlas cuando quieras.' : 'Consulta su estado y crea una copia fácilmente.'}</Text>
          </View>
          <Pressable
            onPress={() => void load(true)}
            accessibilityRole="button"
            accessibilityLabel="Actualizar lista"
            style={({ pressed }) => [styles.iconButton, pressed && styles.pressed]}
            hitSlop={4}
          >
            <Ionicons name="refresh-outline" size={20} color={theme.colors.primary} />
          </Pressable>
        </View>

        {user?.rol === 'admin' && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={showArchived ? 'Ver bases activas' : 'Ver bases archivadas'}
            onPress={() => setShowArchived((value) => !value)}
            style={styles.archiveToggle}
          >
            <Ionicons name={showArchived ? 'arrow-back-outline' : 'archive-outline'} size={17} color={theme.colors.primary} />
            <Text style={styles.archiveToggleText}>{showArchived ? 'Volver a mis bases' : 'Ver archivadas'}</Text>
          </Pressable>
        )}

        {loading ? <ActivityIndicator style={styles.loading} color={theme.colors.primary} /> : (
          <View>
            {projects.map((project) => (
              <ProjectCard
                key={project.id}
                project={project}
                archived={showArchived}
                canStartBackup={user?.rol === 'admin' && !showArchived}
                request={request}
                onCompleted={() => void load(true)}
              />
            ))}
            {!projects.length && (
              <View style={styles.emptyCard}>
                <View style={styles.emptyIcon}><Ionicons name={showArchived ? 'archive-outline' : 'server-outline'} size={26} color={theme.colors.primary} /></View>
                <Text style={styles.emptyTitle}>{showArchived ? 'No tienes bases archivadas' : 'Empieza con tu primera base'}</Text>
                <Text style={styles.emptyText}>
                  {showArchived
                    ? 'Cuando archives una base, aparecerá aquí para que puedas reactivarla.'
                    : 'Te guiaremos para conectar tu base de datos de forma segura. No necesitas conocer comandos.'}
                </Text>
                {!showArchived && user?.rol === 'admin' && (
                  <AppButton title="Conectar mi primera base" icon="arrow-forward" onPress={() => router.push('/(tabs)/connect')} />
                )}
              </View>
            )}
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { paddingHorizontal: 20, paddingTop: 12, paddingBottom: 34 },
  topRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 },
  greetingBlock: { flex: 1, paddingRight: 14 },
  greeting: { color: theme.colors.textSecondary, fontSize: 14, fontWeight: '500' },
  name: { color: theme.colors.text, fontSize: 26, lineHeight: 32, fontWeight: '700', letterSpacing: -0.4, marginTop: 2 },
  brandMark: { width: 46, height: 46, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primarySoft },
  hero: { backgroundColor: theme.colors.primaryDark, borderRadius: theme.radius.large, padding: 21, ...theme.shadow.card },
  heroTop: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  heroIcon: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center', borderRadius: 12, backgroundColor: 'rgba(255,255,255,0.15)' },
  heroEyebrow: { color: '#D1E9E6', fontSize: 11, fontWeight: '700', letterSpacing: 0.7 },
  heroTitle: { color: theme.colors.white, fontSize: 22, lineHeight: 28, fontWeight: '700', marginTop: 15 },
  heroText: { color: '#D8E8E6', fontSize: 14, lineHeight: 21, marginTop: 6, marginBottom: 17 },
  heroStats: { flexDirection: 'row', alignItems: 'center', marginTop: 19, paddingTop: 15, borderTopWidth: 1, borderTopColor: 'rgba(255,255,255,0.2)' },
  stat: { flex: 1 },
  statValue: { color: theme.colors.white, fontSize: 19, fontWeight: '700' },
  statLabel: { color: '#D1E9E6', fontSize: 11, marginTop: 3 },
  statDivider: { width: 1, height: 33, backgroundColor: 'rgba(255,255,255,0.2)', marginHorizontal: 14 },
  sectionHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 27, marginBottom: 4 },
  sectionTitle: { color: theme.colors.text, fontSize: 19, fontWeight: '700' },
  sectionSubtitle: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18, marginTop: 4, maxWidth: 290 },
  iconButton: { width: 46, height: 46, borderRadius: 15, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  archiveToggle: { minHeight: 44, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 7, paddingRight: 12, marginBottom: 10 },
  archiveToggleText: { color: theme.colors.primary, fontSize: 13, fontWeight: '700' },
  loading: { marginTop: 35 },
  emptyCard: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 21, borderWidth: 1, borderColor: theme.colors.border, marginTop: 8, ...theme.shadow.card },
  emptyIcon: { width: 50, height: 50, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primarySoft, borderRadius: 17, marginBottom: 14 },
  emptyTitle: { color: theme.colors.text, fontSize: 17, fontWeight: '700' },
  emptyText: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21, marginTop: 7, marginBottom: 17 },
  pressed: { opacity: 0.8 },
});
