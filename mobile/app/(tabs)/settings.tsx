import { Ionicons } from '@expo/vector-icons';
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function SettingsScreen() {
  const { user, signOut } = useSession();
  function handleLogout() {
    Alert.alert('Cerrar sesión', '¿Quieres salir de tu cuenta?', [
      { text: 'Seguir aquí', style: 'cancel' },
      { text: 'Cerrar sesión', style: 'destructive', onPress: () => void signOut() },
    ]);
  }
  const initials = (user?.username || 'A').slice(0, 1).toUpperCase();
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.content}>
        <Text style={styles.kicker}>TU ESPACIO</Text>
        <Text style={styles.title}>Cuenta</Text>
        <View style={styles.profile}>
          <View style={styles.avatar}><Text style={styles.initials}>{initials}</Text></View>
          <View style={styles.profileCopy}><Text style={styles.name}>{user?.username ?? 'Usuario'}</Text><Text style={styles.caption}>Cuenta personal</Text></View>
          <Ionicons name="checkmark-circle" size={21} color={theme.colors.success} />
        </View>
        <View style={styles.security}>
          <View style={styles.securityIcon}><Ionicons name="shield-checkmark-outline" size={20} color={theme.colors.success} /></View>
          <View style={styles.securityCopy}><Text style={styles.securityTitle}>Tu información está protegida</Text><Text style={styles.securityText}>Tus conexiones y proyectos son privados para tu cuenta.</Text></View>
        </View>
        <Pressable accessibilityRole="button" onPress={handleLogout} style={({ pressed }) => [styles.logoutButton, pressed && styles.pressed]}>
          <Ionicons name="log-out-outline" size={20} color={theme.colors.danger} />
          <Text style={styles.logoutText}>Cerrar sesión</Text>
        </Pressable>
        <Text style={styles.footer}>Aegis · App móvil</Text>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: theme.spacing.lg, paddingTop: theme.spacing.md },
  kicker: { color: theme.colors.primary, fontSize: 11, letterSpacing: 1.2, fontWeight: '800', marginBottom: 7 },
  title: { color: theme.colors.text, fontSize: 29, fontWeight: '800', letterSpacing: -0.6, marginBottom: 20 },
  profile: { minHeight: 90, flexDirection: 'row', alignItems: 'center', backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 17, borderWidth: 1, borderColor: theme.colors.border, ...theme.shadow.card },
  avatar: { width: 50, height: 50, borderRadius: 18, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  initials: { color: theme.colors.primaryDark, fontSize: 21, fontWeight: '800' },
  profileCopy: { flex: 1, marginLeft: 13 },
  name: { color: theme.colors.text, fontSize: 16, fontWeight: '700' },
  caption: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 4 },
  security: { flexDirection: 'row', alignItems: 'center', backgroundColor: theme.colors.successSoft, borderRadius: theme.radius.medium, padding: 14, marginTop: 15 },
  securityIcon: { width: 36, height: 36, borderRadius: 12, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' },
  securityCopy: { flex: 1, marginLeft: 11 },
  securityTitle: { color: theme.colors.text, fontSize: 13, fontWeight: '700' },
  securityText: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 3 },
  logoutButton: { minHeight: 54, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, backgroundColor: theme.colors.surface, borderRadius: theme.radius.medium, marginTop: 25, borderWidth: 1, borderColor: theme.colors.dangerSoft },
  logoutText: { color: theme.colors.danger, fontSize: 15, fontWeight: '700' },
  pressed: { opacity: 0.82 },
  footer: { color: theme.colors.textMuted, fontSize: 12, textAlign: 'center', marginTop: 30 },
});
