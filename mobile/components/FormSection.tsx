import { PropsWithChildren } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { theme } from '@/theme';

type Props = PropsWithChildren<{ step?: number; title: string; subtitle?: string }>;

/** Bloque de un formulario. `step` numera los pasos cuando el formulario es una secuencia. */
export default function FormSection({ step, title, subtitle, children }: Props) {
  return (
    <View style={styles.section}>
      <View style={styles.header}>
        {step != null && <View style={styles.step}><Text style={styles.stepText}>{step}</Text></View>}
        <View style={styles.headerCopy}>
          <Text style={styles.title}>{title}</Text>
          {!!subtitle && <Text style={styles.subtitle}>{subtitle}</Text>}
        </View>
      </View>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  section: { padding: 18, paddingBottom: 4, marginBottom: 14, borderRadius: theme.radius.large, backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border },
  header: { flexDirection: 'row', gap: 12, marginBottom: 16 },
  step: { width: 28, height: 28, borderRadius: 14, backgroundColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center' },
  stepText: { color: theme.colors.white, fontSize: 14, fontWeight: '800' },
  headerCopy: { flex: 1 },
  title: { color: theme.colors.text, ...theme.type.heading },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.small, marginTop: 3 },
});
