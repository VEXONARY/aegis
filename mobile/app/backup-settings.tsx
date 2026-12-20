import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import Notice from '@/components/Notice';
import { useFeedback } from '@/components/Feedback';
import { friendlyError } from '@/services/messages';
import { Project, listProjects } from '@/services/projects';
import { describeSchedule } from '@/services/schedule';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function BackupSettingsScreen() {
  const { ready, user, request } = useSession();
  const { notify } = useFeedback();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setProjects(await listProjects(request));
    } catch (error) {
      notify('danger', 'No pudimos cargar tus bases', friendlyError(error));
    } finally {
      setLoading(false);
    }
  }, [notify, request]);

  useEffect(() => { void load(); }, [load]);

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (!user) return <Redirect href="/welcome" />;

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.column}>
          <Pressable accessibilityRole="button" onPress={() => router.back()} style={styles.back}>
            <Ionicons name="chevron-back" size={20} color={theme.colors.secondary} />
            <Text style={styles.backText}>Mi cuenta</Text>
          </Pressable>
          <Text style={styles.title}>Copias automáticas</Text>
          <Text style={styles.subtitle}>Cada base tiene su propio horario.</Text>
          {user.rol !== 'admin' && (
            <View style={styles.notice}>
              <Notice tone="info" title="Solo consulta" message="Pide a quien administra Aegis que cambie estos horarios." />
            </View>
          )}
          <View style={styles.group}>
            {loading ? <ActivityIndicator color={theme.colors.secondary} style={styles.loading} /> : projects.length ? projects.map((project, index) => (
              <Pressable
                key={project.id}
                accessibilityRole={user.rol === 'admin' ? 'button' : undefined}
                disabled={user.rol !== 'admin'}
                onPress={() => router.push({ pathname: '/projects/[id]/edit', params: { id: String(project.id) } })}
                style={[styles.projectRow, index > 0 && styles.projectDivider, user.rol !== 'admin' && styles.readOnly]}
              >
                <View style={styles.projectCopy}>
                  <Text style={styles.projectName} numberOfLines={1}>{project.nombre}</Text>
                  <Text style={styles.projectSchedule}>{project.activo ? describeSchedule(project.schedule) : 'En pausa'}</Text>
                </View>
                {user.rol === 'admin' && <Ionicons name="create-outline" size={20} color={theme.colors.secondary} />}
              </Pressable>
            )) : <Text style={styles.empty}>Conecta una base para configurar sus copias.</Text>}
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 8, paddingBottom: 36 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  back: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 2, paddingRight: 12 },
  backText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  title: { color: theme.colors.text, ...theme.type.display },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.small, marginTop: 4, marginBottom: 18 },
  notice: { marginBottom: 14 },
  group: { borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, paddingHorizontal: 18 },
  loading: { paddingVertical: 18 },
  projectRow: { minHeight: 68, flexDirection: 'row', alignItems: 'center', gap: 12 },
  projectDivider: { borderTopWidth: 1, borderTopColor: theme.colors.border },
  projectCopy: { flex: 1 },
  projectName: { color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  projectSchedule: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 3 },
  readOnly: { opacity: 0.85 },
  empty: { color: theme.colors.textSecondary, fontSize: 14, paddingVertical: 18 },
});
