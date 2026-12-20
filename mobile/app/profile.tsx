import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import PasswordRequirements from '@/components/PasswordRequirements';
import { useFeedback } from '@/components/Feedback';
import { Project, listProjects } from '@/services/projects';
import { describeSchedule } from '@/services/schedule';
import { useSession } from '@/services/session';
import { passwordIsStrong } from '@/services/passwordRules';
import { friendlyError } from '@/services/messages';
import { theme } from '@/theme';

export default function ProfileScreen() {
  const { ready, user, request, updateUser, signOut } = useSession();
  const { notify } = useFeedback();
  const [username, setUsername] = useState(user?.username ?? '');
  const [savingName, setSavingName] = useState(false);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);

  useEffect(() => {
    if (user) setUsername(user.username);
  }, [user?.username]);

  useEffect(() => {
    if (!user) return;
    void listProjects(request).then(setProjects).catch((error) => {
      notify('danger', 'No pudimos cargar tus bases', friendlyError(error));
    }).finally(() => setLoadingProjects(false));
  }, [notify, request, user]);

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (!user) return <Redirect href="/welcome" />;

  async function saveUsername() {
    const value = username.trim();
    if (!value || value === user.username) return;
    setSavingName(true);
    try {
      const result = await request<{ username: string }>('/auth/profile', {
        method: 'PATCH', body: JSON.stringify({ username: value }),
      });
      updateUser({ ...user, username: result.username });
      notify('success', 'Nombre actualizado');
    } catch (error) {
      notify('danger', 'No pudimos guardar el nombre', friendlyError(error));
    } finally {
      setSavingName(false);
    }
  }

  async function changePassword() {
    if (!currentPassword || !passwordIsStrong(newPassword) || newPassword !== confirmation) return;
    setSavingPassword(true);
    try {
      await request<{ ok: boolean; detail: string }>('/auth/change-password', {
        method: 'POST', body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      notify('success', 'Contraseña actualizada', 'Inicia sesión con tu nueva contraseña.');
      await signOut();
      router.replace('/login');
    } catch (error) {
      notify('danger', 'No pudimos cambiar la contraseña', friendlyError(error));
    } finally {
      setSavingPassword(false);
    }
  }

  const passwordReady = Boolean(currentPassword) && passwordIsStrong(newPassword) && newPassword === confirmation;

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            <Pressable accessibilityRole="button" onPress={() => router.back()} style={styles.back}>
              <Ionicons name="chevron-back" size={20} color={theme.colors.secondary} />
              <Text style={styles.backText}>Mi cuenta</Text>
            </Pressable>
            <Text style={styles.title}>Perfil</Text>

            <FormSection title="Nombre de usuario" subtitle="Este nombre aparece en tu cuenta.">
              <Field
                label="Nombre de usuario"
                value={username}
                onChangeText={setUsername}
                placeholder="Tu nombre de usuario"
                hint="3–32 caracteres; letras, números, punto, guion o guion bajo."
                autoComplete="username"
                textContentType="username"
                maxLength={32}
              />
              <AppButton
                title="Guardar nombre"
                loadingTitle="Guardando…"
                icon="checkmark"
                size="compact"
                loading={savingName}
                disabled={!username.trim() || username.trim() === user.username}
                onPress={() => void saveUsername()}
              />
            </FormSection>

            <FormSection title="Contraseña" subtitle="Confirma tu contraseña actual para cambiarla.">
              <Field label="Contraseña actual" value={currentPassword} onChangeText={setCurrentPassword} secure textContentType="password" autoComplete="current-password" />
              <Field label="Nueva contraseña" value={newPassword} onChangeText={setNewPassword} secure textContentType="newPassword" autoComplete="new-password" />
              <Field label="Repite la contraseña" value={confirmation} onChangeText={setConfirmation} secure textContentType="newPassword" returnKeyType="done" />
              <PasswordRequirements password={newPassword} confirmation={confirmation} />
              <AppButton
                title="Cambiar contraseña"
                loadingTitle="Actualizando…"
                icon="lock-closed-outline"
                size="compact"
                loading={savingPassword}
                disabled={!passwordReady}
                onPress={() => void changePassword()}
              />
            </FormSection>

            <FormSection title="Copias automáticas" subtitle="El horario se configura por separado para cada base.">
              {loadingProjects ? (
                <View style={styles.projectLoading}><ActivityIndicator color={theme.colors.secondary} /></View>
              ) : projects.length ? projects.map((project) => (
                <Pressable
                  key={project.id}
                  accessibilityRole={user.rol === 'admin' ? 'button' : undefined}
                  disabled={user.rol !== 'admin'}
                  onPress={() => router.push({ pathname: '/projects/[id]/edit', params: { id: String(project.id) } })}
                  style={[styles.projectRow, user.rol !== 'admin' && styles.projectReadOnly]}
                >
                  <View style={styles.projectCopy}>
                    <Text style={styles.projectName} numberOfLines={1}>{project.nombre}</Text>
                    <Text style={styles.projectSchedule}>{project.activo ? describeSchedule(project.schedule || '') : 'En pausa'}</Text>
                  </View>
                  {user.rol === 'admin' && <Ionicons name="chevron-forward" size={19} color={theme.colors.textMuted} />}
                </Pressable>
              )) : <Text style={styles.empty}>Conecta una base para configurar sus copias.</Text>}
              {user.rol !== 'admin' && <Text style={styles.readOnly}>Solo quien administra las bases puede cambiar estos horarios.</Text>}
            </FormSection>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 8, paddingBottom: 36 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  back: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 2, paddingRight: 12 },
  backText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  title: { color: theme.colors.text, ...theme.type.display, marginBottom: 18 },
  projectLoading: { paddingVertical: 16, alignItems: 'center' },
  projectRow: { minHeight: 58, flexDirection: 'row', alignItems: 'center', gap: 12, borderTopWidth: 1, borderTopColor: theme.colors.border },
  projectCopy: { flex: 1 },
  projectName: { color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  projectSchedule: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 3 },
  projectReadOnly: { opacity: 0.8 },
  empty: { color: theme.colors.textSecondary, fontSize: 14, paddingVertical: 8 },
  readOnly: { color: theme.colors.textMuted, fontSize: 12, lineHeight: 17, marginTop: 6 },
});
