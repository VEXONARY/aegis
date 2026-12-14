import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { theme } from '@/theme';

type Props = {
  title: string;
  onPress: () => void;
  icon?: keyof typeof Ionicons.glyphMap;
  variant?: 'primary' | 'secondary' | 'quiet' | 'danger';
  size?: 'regular' | 'compact';
  disabled?: boolean;
  loading?: boolean;
  /** Texto que se muestra mientras la acción está en curso. */
  loadingTitle?: string;
  accessibilityLabel?: string;
};

const palette = {
  primary: { background: theme.colors.primary, label: theme.colors.onPrimary, border: theme.colors.primary },
  secondary: { background: theme.colors.primarySoft, label: theme.colors.secondary, border: theme.colors.borderStrong },
  quiet: { background: 'transparent', label: theme.colors.textSecondary, border: 'transparent' },
  danger: { background: theme.colors.danger, label: '#2A0710', border: theme.colors.danger },
};

export default function AppButton({
  title,
  onPress,
  icon,
  variant = 'primary',
  size = 'regular',
  disabled = false,
  loading = false,
  loadingTitle,
  accessibilityLabel,
}: Props) {
  const inactive = disabled || loading;
  const colors = palette[variant];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel || title}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        size === 'compact' && styles.compact,
        { backgroundColor: colors.background, borderColor: colors.border },
        variant === 'primary' && !inactive && theme.shadow.glow,
        pressed && !inactive && (variant === 'primary' ? styles.primaryPressed : styles.pressed),
        disabled && !loading && styles.disabled,
      ]}
    >
      <View style={styles.content}>
        {loading
          ? <ActivityIndicator size="small" color={colors.label} />
          : icon && <Ionicons name={icon} size={size === 'compact' ? 17 : 19} color={colors.label} />}
        <Text style={[styles.label, size === 'compact' && styles.compactLabel, { color: colors.label }]}>
          {loading && loadingTitle ? loadingTitle : title}
        </Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    minHeight: 52,
    paddingHorizontal: 18,
    borderRadius: theme.radius.medium,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  compact: { minHeight: 44, paddingHorizontal: 14, borderRadius: theme.radius.small },
  content: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9 },
  label: { fontSize: 15, fontWeight: '700', letterSpacing: 0.1 },
  compactLabel: { fontSize: 14 },
  disabled: { opacity: 0.42 },
  pressed: { opacity: 0.75 },
  primaryPressed: { backgroundColor: theme.colors.primaryPressed },
});
