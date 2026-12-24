import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { useFeedback } from '@/components/Feedback';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

function Row({ icon, title, text, ok }: { icon: keyof typeof Ionicons.glyphMap; title: string; text: string; ok?: boolean }) {
  return (
    <View style={styles.row}>
      <Ionicons name={icon} size={20} color={ok ? theme.colors.success : theme.colors.secondary} />
      <View style={styles.rowCopy}>
        <Text style={styles.rowTitle}>{title}</Text>
        <Text style={styles.rowText}>{text}</Text>
      </View>
    </View>
  );
}

function SettingLink({ icon, title, text, onPress }: { icon: keyof typeof Ionicons.glyphMap; title: string; text: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={styles.settingLink}>
      <Ionicons name={icon} size={20} color={theme.colors.secondary} />
      <View style={styles.rowCopy}>
        <Text style={styles.rowTitle}>{title}</Text>
        <Text style={styles.rowText}>{text}</Text>
      </View>
      <Ionicons name="create-outline" size={20} color={theme.colors.secondary} />
    </Pressable>
  );
}

export default function SettingsScreen() {
  const { user, server, signOut } = useSession();
  const { confirm, notify } = useFeedback();

  async function handleLogout() {
    const ok = await confirm({
      title: '¿Cerrar sesión?',
      message: 'Tus bases y copias seguirán guardadas. Para volver solo tendrás que entrar con tu usuario y contraseña.',
      confirmLabel: 'Cerrar sesión',
      cancelLabel: 'Seguir aquí',
      icon: 'log-out-outline',
    });
    if (!ok) return;
    await signOut();
    notify('info', 'Sesión cerrada', 'Hasta pronto.');
  }

  async function handleChangeServer() {
    const ok = await confirm({
      title: 'Cambiar servidor',
      message: 'Se cerrará tu sesión actual. Tus conexiones y trabajos locales se mantendrán separados por servidor.',
      confirmLabel: 'Continuar',
      cancelLabel: 'Seguir aquí',
      icon: 'swap-horizontal-outline',
    });
    if (!ok) return;
    await signOut();
    router.replace('/connect-server');
  }

  const initial = (user?.username || 'A').slice(0, 1).toUpperCase();
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.column}>
          <Text style={styles.title}>Mi cuenta</Text>

          <Pressable accessibilityRole="button" accessibilityLabel="Editar nombre de usuario" onPress={() => router.push('/profile')} style={styles.profile}>
            <View style={styles.avatar}><Text style={styles.initial}>{initial}</Text></View>
            <View style={styles.profileCopy}>
              <Text style={styles.name} numberOfLines={1}>{user?.username ?? 'Usuario'}</Text>
              <Text style={styles.caption}>{user?.rol === 'admin' ? 'Puedes agregar y administrar bases' : 'Puedes consultar las bases de tu espacio'}</Text>
            </View>
            <Ionicons name="create-outline" size={20} color={theme.colors.secondary} />
          </Pressable>

          {server && (
            <View style={styles.server}>
              <View style={styles.serverIcon}><Ionicons name="server-outline" size={21} color={theme.colors.secondary} /></View>
              <View style={styles.profileCopy}>
                <Text style={styles.rowTitle}>Tu servidor</Text>
                <Text style={styles.rowText} numberOfLines={1}>{new URL(server.apiBaseUrl).host}</Text>
              </View>
              <AppButton title="Cambiar" icon="swap-horizontal-outline" size="compact" variant="secondary" onPress={() => void handleChangeServer()} />
            </View>
          )}

          <Text style={styles.sectionTitle}>Seguridad</Text>
          <View style={styles.group}>
            <Row icon="shield-checkmark" ok title="Bases privadas" text="Solo tu cuenta puede ver y usar tus bases." />
            <View style={styles.divider} />
            <Row icon="lock-closed" ok title="Accesos cifrados" text="Las contraseñas de tus bases y las copias se guardan cifradas." />
            <View style={styles.divider} />
            <Row
              icon={user?.totp_enabled ? 'phone-portrait' : 'phone-portrait-outline'}
              ok={user?.totp_enabled}
              title={user?.totp_enabled ? 'Verificación en dos pasos activa' : 'Verificación en dos pasos desactivada'}
              text={user?.totp_enabled ? 'Al entrar te pedimos un código de tu app de autenticación.' : 'Pide a quien administra Aegis que la active para mayor protección.'}
            />
            <View style={styles.divider} />
            <SettingLink
              icon="lock-closed-outline"
              title="Contraseña"
              text="Cambiar la contraseña de tu cuenta."
              onPress={() => router.push('/change-password')}
            />
          </View>

          <Text style={styles.sectionTitle}>Copias automáticas</Text>
          <View style={styles.group}>
            <SettingLink
              icon="cloud-download-outline"
              title="Frecuencia por base"
              text="Consulta y ajusta cuándo se guarda cada copia."
              onPress={() => router.push('/backup-settings')}
            />
          </View>

          <View style={styles.logout}>
            <AppButton title="Cerrar sesión" icon="log-out-outline" variant="secondary" onPress={() => void handleLogout()} />
          </View>

        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 16, paddingBottom: 34 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  title: { color: theme.colors.text, ...theme.type.display, marginBottom: 20 },
  profile: { flexDirection: 'row', alignItems: 'center', gap: 14, padding: 18, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  server: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, marginTop: 12, borderRadius: theme.radius.medium, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  serverIcon: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 20, backgroundColor: theme.colors.surfaceSoft },
  avatar: { width: 54, height: 54, borderRadius: 27, backgroundColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center' },
  initial: { color: theme.colors.white, fontSize: 22, fontWeight: '800' },
  profileCopy: { flex: 1 },
  name: { color: theme.colors.text, fontSize: 18, fontWeight: '700' },
  caption: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18, marginTop: 3 },
  sectionTitle: { color: theme.colors.textSecondary, fontSize: 14, fontWeight: '600', marginTop: 28, marginBottom: 10 },
  group: { borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, paddingHorizontal: 16 },
  row: { flexDirection: 'row', gap: 14, paddingVertical: 15 },
  rowCopy: { flex: 1 },
  rowTitle: { color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  rowText: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 3 },
  divider: { height: 1, backgroundColor: theme.colors.border, marginLeft: 34 },
  settingLink: { minHeight: 70, flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 12 },
  logout: { marginTop: 28 },
});
