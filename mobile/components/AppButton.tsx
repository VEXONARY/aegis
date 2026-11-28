import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { theme } from '@/theme';

type Props = {
  title: string;
  onPress: () => void;
  icon?: keyof typeof Ionicons.glyphMap;
  variant?: 'primary' | 'secondary' | 'quiet' | 'danger';
  disabled?: boolean;
  loading?: boolean;
  accessibilityLabel?: string;
};

export default function AppButton({
  title,
  onPress,
  icon,
  variant = 'primary',
  disabled = false,
  loading = false,
  accessibilityLabel,
}: Props) {
  const inactive = disabled || loading;
  const labelStyle = {
    primary: styles.primaryLabel,
    secondary: styles.secondaryLabel,
    quiet: styles.quietLabel,
    danger: styles.dangerLabel,
  }[variant];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel || title}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        styles[variant],
        inactive && styles.inactive,
        pressed && !inactive && styles.pressed,
      ]}
    >
      {loading ? <ActivityIndicator color={variant === 'primary' ? theme.colors.white : theme.colors.primary} /> : (
        <View style={styles.content}>
          {icon && <Ionicons name={icon} size={19} color={variant === 'primary' || variant === 'danger' ? theme.colors.white : theme.colors.primary} />}
          <Text style={[styles.label, labelStyle]}>{title}</Text>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    minHeight: 52,
    paddingHorizontal: 18,
    borderRadius: theme.radius.medium,
    alignItems: 'center',
    justifyContent: 'center',
  },
  content: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9 },
  primary: { backgroundColor: theme.colors.primary },
  secondary: { backgroundColor: theme.colors.primarySoft },
  quiet: { backgroundColor: theme.colors.surface },
  danger: { backgroundColor: theme.colors.danger },
  label: { fontSize: 15, fontWeight: '700', letterSpacing: 0.1 },
  primaryLabel: { color: theme.colors.white },
  secondaryLabel: { color: theme.colors.primaryDark },
  quietLabel: { color: theme.colors.textSecondary },
  dangerLabel: { color: theme.colors.white },
  inactive: { opacity: 0.5 },
  pressed: { opacity: 0.82 },
});
