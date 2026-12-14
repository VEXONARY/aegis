import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import Notice from '@/components/Notice';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

type Option = {
  title: string;
  text: string;
  hint: string;
  icon: keyof typeof Ionicons.glyphMap;
  onPress: () => void;
};

function Choice({ title, text, hint, icon, onPress }: Option) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${title}. ${text}`} onPress={onPress} style={({ pressed }) => [styles.card, pressed && styles.pressed]}>
      <View style={styles.cardIcon}><Ionicons name={icon} size={24} color={theme.colors.secondary} /></View>
      <View style={styles.cardCopy}>
        <Text style={styles.cardTitle}>{title}</Text>
        <Text style={styles.cardText}>{text}</Text>
        <Text style={styles.cardHint}>{hint}</Text>
      </View>
      <Ionicons name="chevron-forward" size={20} color={theme.colors.textMuted} />
    </Pressable>
  );
}

export default function ConnectScreen() {
  const { user } = useSession();
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.column}>
          <Text style={styles.title}>Agregar una base</Text>
          <Text style={styles.subtitle}>¿Dónde está la base que quieres proteger?</Text>
          {user?.rol === 'admin' ? (
            <>
              <Choice
                title="En mi propio servidor"
                text="Escribe la dirección, el nombre de la base y el acceso."
                hint="Para cualquier PostgreSQL: hosting, nube o servidor propio."
                icon="server-outline"
                onPress={() => router.push('/projects/new')}
              />
              <Choice
                title="En Supabase"
                text="Conecta tu cuenta y elige los proyectos que quieres traer."
                hint="Solo necesitas un token de acceso de Supabase."
                icon="cloud-outline"
                onPress={() => router.push('/import/supabase')}
              />
              <View style={styles.privacy}>
                <Notice tone="success" icon="lock-closed" title="Tus accesos quedan protegidos" message="Guardamos las contraseñas cifradas en el servidor, nunca en este dispositivo. Solo tu cuenta ve tus bases." />
              </View>
            </>
          ) : (
            <Notice tone="info" title="Tu cuenta no puede agregar bases" message="Pide a quien administra tu espacio que te dé permiso para agregarlas." />
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  content: { padding: 20, paddingTop: 16, paddingBottom: 34 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  title: { color: theme.colors.text, ...theme.type.display },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 6, marginBottom: 22 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 14, backgroundColor: theme.colors.surface, borderRadius: theme.radius.large, padding: 18, marginBottom: 12, borderWidth: 1, borderColor: theme.colors.border },
  pressed: { borderColor: theme.colors.primary, backgroundColor: theme.colors.surfaceRaised },
  cardIcon: { width: 50, height: 50, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.primarySoft },
  cardCopy: { flex: 1 },
  cardTitle: { color: theme.colors.text, fontSize: 17, fontWeight: '700' },
  cardText: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 20, marginTop: 4 },
  cardHint: { color: theme.colors.textMuted, fontSize: 12, lineHeight: 17, marginTop: 6 },
  privacy: { marginTop: 10 },
});
