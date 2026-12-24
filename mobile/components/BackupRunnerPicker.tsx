import { Ionicons } from '@expo/vector-icons';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import { theme } from '@/theme';

type Runner = 'server' | 'device';

export default function BackupRunnerPicker({ value, onChange }: { value: Runner; onChange: (value: Runner) => void }) {
  if (Platform.OS !== 'android') return null;
  const options: { value: Runner; icon: keyof typeof Ionicons.glyphMap; title: string; detail: string }[] = [
    { value: 'server', icon: 'server-outline', title: 'Mi servidor', detail: 'Aegis se conecta y guarda la copia en el servidor que instalaste.' },
    { value: 'device', icon: 'phone-portrait-outline', title: 'Este Android', detail: 'El teléfono se conecta a PostgreSQL y envía la copia a tu servidor Aegis.' },
  ];
  return (
    <View style={styles.list}>
      {options.map((option) => {
        const selected = value === option.value;
        return (
          <Pressable key={option.value} accessibilityRole="radio" accessibilityState={{ selected }} onPress={() => onChange(option.value)} style={[styles.card, selected && styles.selected]}>
            <Ionicons name={option.icon} size={20} color={selected ? theme.colors.secondary : theme.colors.textMuted} />
            <View style={styles.copy}>
              <Text style={styles.title}>{option.title}</Text>
              <Text style={styles.detail}>{option.detail}</Text>
            </View>
            <Ionicons name={selected ? 'radio-button-on' : 'radio-button-off'} size={19} color={selected ? theme.colors.secondary : theme.colors.textMuted} />
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  list: { gap: 8 },
  card: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 12, borderWidth: 1, borderColor: theme.colors.border, borderRadius: theme.radius.medium, backgroundColor: theme.colors.background },
  selected: { borderColor: theme.colors.secondary, backgroundColor: theme.colors.primarySoft },
  copy: { flex: 1 },
  title: { color: theme.colors.text, fontSize: 14, fontWeight: '700' },
  detail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 2 },
});
