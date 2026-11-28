import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function ConnectScreen() {
  const { user } = useSession();
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.headingIcon}><Ionicons name="link-outline" size={22} color={theme.colors.primary} /></View>
        <Text style={styles.kicker}>EMPIEZA AQUÍ</Text>
        <Text style={styles.title}>Conecta tus datos</Text>
        <Text style={styles.subtitle}>Elige cómo agregar tu base. Tus conexiones quedan asociadas a tu cuenta.</Text>
        {user?.rol === 'admin' ? <>
          <Pressable accessibilityRole="button" onPress={() => router.push('/projects/new')} style={({ pressed }) => [styles.card, pressed && styles.pressed]}>
            <View style={styles.cardIcon}><Ionicons name="server-outline" size={22} color={theme.colors.primary} /></View>
            <View style={styles.cardCopy}><Text style={styles.cardTitle}>Conectar una base</Text><Text style={styles.cardText}>Añade los datos de acceso de tu servidor PostgreSQL.</Text></View>
            <Ionicons name="chevron-forward" size={20} color={theme.colors.textMuted} />
          </Pressable>
          <Pressable accessibilityRole="button" onPress={() => router.push('/import/supabase')} style={({ pressed }) => [styles.card, pressed && styles.pressed]}>
            <View style={[styles.cardIcon, styles.supabaseIcon]}><Ionicons name="cloud-outline" size={22} color={theme.colors.primary} /></View>
            <View style={styles.cardCopy}><Text style={styles.cardTitle}>Traer desde Supabase</Text><Text style={styles.cardText}>Importa una conexión existente en unos pasos.</Text></View>
            <Ionicons name="chevron-forward" size={20} color={theme.colors.textMuted} />
          </Pressable>
          <View style={styles.privacy}><Ionicons name="lock-closed-outline" size={16} color={theme.colors.success} /><Text style={styles.privacyText}>Las credenciales se protegen y solo tú puedes ver tus proyectos.</Text></View>
        </> : <View style={styles.infoCard}><Text style={styles.infoText}>Tu cuenta aún no puede agregar conexiones. Contacta a quien administra tu espacio.</Text></View>}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: theme.spacing.lg, paddingTop: theme.spacing.md },
  headingIcon: { width: 48, height: 48, borderRadius: 16, backgroundColor: theme.colors.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 18 },
  kicker: { color: theme.colors.primary, fontSize: 11, letterSpacing: 1.2, fontWeight: '800', marginBottom: 7 },
  title: { color: theme.colors.text, fontSize: 29, fontWeight: '800', letterSpacing: -0.6 },
  subtitle: { color: theme.colors.textSecondary, fontSize: 15, lineHeight: 22, marginTop: 8, marginBottom: 22 },
  card: { minHeight: 104, flexDirection: 'row', alignItems: 'center', backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 16, marginBottom: 12, borderWidth: 1, borderColor: theme.colors.border, ...theme.shadow.card },
  pressed: { opacity: 0.82 },
  cardIcon: { width: 48, height: 48, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primarySoft },
  supabaseIcon: { backgroundColor: theme.colors.accentSoft },
  cardCopy: { flex: 1, marginHorizontal: 13 },
  cardTitle: { color: theme.colors.text, fontSize: 16, fontWeight: '700' },
  cardText: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 4 },
  privacy: { flexDirection: 'row', alignItems: 'center', gap: 9, backgroundColor: theme.colors.successSoft, borderRadius: theme.radius.medium, padding: 14, marginTop: 7 },
  privacyText: { flex: 1, color: theme.colors.textSecondary, fontSize: 12, lineHeight: 18 },
  infoCard: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 18, borderWidth: 1, borderColor: theme.colors.border },
  infoText: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 21 },
});
