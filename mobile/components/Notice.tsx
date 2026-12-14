import { Ionicons } from '@expo/vector-icons';
import { PropsWithChildren, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Tone, toneStyle } from '@/components/Feedback';
import { theme } from '@/theme';

type Props = PropsWithChildren<{
  tone?: Tone;
  title: string;
  message?: string;
  icon?: keyof typeof Ionicons.glyphMap;
  /** Detalle técnico que solo se muestra si la persona lo pide. */
  details?: string;
}>;

/** Mensaje dentro de la pantalla: resultados, avisos y errores. */
export default function Notice({ tone = 'info', title, message, icon, details, children }: Props) {
  const [open, setOpen] = useState(false);
  const style = toneStyle[tone];
  return (
    <View style={[styles.box, { backgroundColor: style.soft, borderColor: style.color }]} accessibilityRole={tone === 'danger' ? 'alert' : undefined}>
      <Ionicons name={icon ?? style.icon} size={20} color={style.color} style={styles.icon} />
      <View style={styles.copy}>
        <Text style={styles.title}>{title}</Text>
        {!!message && <Text style={styles.message}>{message}</Text>}
        {children}
        {!!details && (
          <>
            <Pressable onPress={() => setOpen((value) => !value)} accessibilityRole="button" accessibilityState={{ expanded: open }} style={styles.toggle} hitSlop={6}>
              <Text style={styles.toggleText}>{open ? 'Ocultar detalle técnico' : 'Ver detalle técnico'}</Text>
            </Pressable>
            {open && <Text style={styles.details} selectable>{details}</Text>}
          </>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { flexDirection: 'row', gap: 11, padding: 14, borderRadius: theme.radius.medium, borderWidth: 1, borderLeftWidth: 4 },
  icon: { marginTop: 1 },
  copy: { flex: 1 },
  title: { color: theme.colors.text, fontSize: 14, fontWeight: '700', lineHeight: 20 },
  message: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 3 },
  toggle: { alignSelf: 'flex-start', paddingVertical: 6, marginTop: 4 },
  toggleText: { color: theme.colors.secondary, fontSize: 13, fontWeight: '600' },
  details: { color: theme.colors.textMuted, fontSize: 12, lineHeight: 17 },
});
