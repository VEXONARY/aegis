import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { theme } from '@/theme';

type Props = {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  placeholder: string;
  icon: keyof typeof Ionicons.glyphMap;
  secure?: boolean;
  keyboardType?: 'default' | 'number-pad';
  textContentType?: 'username' | 'password' | 'newPassword' | 'oneTimeCode';
  autoCapitalize?: 'none' | 'sentences';
  maxLength?: number;
  hint?: string;
  accessibilityLabel?: string;
};

export default function AuthField({
  label, value, onChangeText, placeholder, icon, secure = false, keyboardType = 'default',
  textContentType, autoCapitalize = 'sentences', maxLength, hint, accessibilityLabel,
}: Props) {
  const [focused, setFocused] = useState(false);
  const [visible, setVisible] = useState(false);
  return (
    <View>
      <Text style={styles.label}>{label}</Text>
      <View style={[styles.inputShell, focused && styles.inputFocused]}>
        <Ionicons name={icon} size={19} color={focused ? theme.colors.primary : theme.colors.textMuted} />
        <TextInput
          value={value}
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={theme.colors.textMuted}
          style={styles.input}
          secureTextEntry={secure && !visible}
          keyboardType={keyboardType}
          textContentType={textContentType}
          autoCapitalize={autoCapitalize}
          autoCorrect={false}
          maxLength={maxLength}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          accessibilityLabel={accessibilityLabel || label}
        />
        {secure && <Pressable
          accessibilityRole="button"
          accessibilityLabel={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
          accessibilityState={{ selected: visible }}
          hitSlop={8}
          onPress={() => setVisible((current) => !current)}
          style={styles.visibilityButton}
        >
          <Ionicons name={visible ? 'eye-off-outline' : 'eye-outline'} size={20} color={theme.colors.textSecondary} />
        </Pressable>}
      </View>
      {!!hint && <Text style={styles.hint}>{hint}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  label: { color: theme.colors.text, fontSize: 13, fontWeight: '700', marginBottom: 7 },
  inputShell: {
    minHeight: 54,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: theme.colors.border,
    borderRadius: theme.radius.small,
    backgroundColor: theme.colors.surfaceRaised,
  },
  inputFocused: { borderColor: theme.colors.primary, backgroundColor: theme.colors.surface, shadowColor: theme.colors.primary, shadowOpacity: 0.08, shadowRadius: 6, shadowOffset: { width: 0, height: 2 } },
  input: { flex: 1, minWidth: 0, minHeight: 52, color: theme.colors.text, fontSize: 15, paddingVertical: 0 },
  visibilityButton: { width: 40, height: 44, alignItems: 'center', justifyContent: 'center', marginRight: -7 },
  hint: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 6 },
});
