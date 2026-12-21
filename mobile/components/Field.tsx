import { Ionicons } from '@expo/vector-icons';
import { ComponentRef, forwardRef, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, TextInputProps, View } from 'react-native';

import { theme } from '@/theme';

type Props = {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  placeholder?: string;
  icon?: keyof typeof Ionicons.glyphMap;
  secure?: boolean;
  optional?: boolean;
  hint?: string;
  hintTone?: 'neutral' | 'success' | 'danger';
  error?: string;
  accessibilityLabel?: string;
  /** Se llama al salir del campo (el foco visual lo gestiona Field). */
  onBlur?: () => void;
} & Pick<TextInputProps,
  'keyboardType' | 'textContentType' | 'autoCapitalize' | 'maxLength' | 'returnKeyType' | 'onSubmitEditing' | 'autoFocus' | 'autoComplete' | 'editable'>;

export type FieldHandle = ComponentRef<typeof TextInput>;

const Field = forwardRef<FieldHandle, Props>(function Field({
  label, value, onChangeText, placeholder, icon, secure = false, optional = false, hint, hintTone = 'neutral', error,
  accessibilityLabel, autoCapitalize = 'none', onBlur, ...inputProps
}, ref) {
  const [focused, setFocused] = useState(false);
  const [visible, setVisible] = useState(false);
  const message = error || hint;
  const tone = error ? 'danger' : hintTone;
  return (
    <View style={styles.wrap}>
      <Text style={styles.label}>
        {label}
        {optional && <Text style={styles.optional}>  (opcional)</Text>}
      </Text>
      <View style={[styles.shell, focused && styles.focused, !!error && styles.invalid]}>
        {icon && <Ionicons name={icon} size={19} color={focused ? theme.colors.secondary : theme.colors.textMuted} />}
        <TextInput
          ref={ref}
          value={value}
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={theme.colors.textMuted}
          selectionColor={theme.colors.secondary}
          style={styles.input}
          secureTextEntry={secure && !visible}
          autoCapitalize={autoCapitalize}
          autoCorrect={false}
          onFocus={() => setFocused(true)}
          onBlur={() => { setFocused(false); onBlur?.(); }}
          accessibilityLabel={accessibilityLabel || label}
          accessibilityHint={message}
          {...inputProps}
        />
        {secure && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
            hitSlop={8}
            onPress={() => setVisible((current) => !current)}
            style={styles.eye}
          >
            <Ionicons name={visible ? 'eye-off-outline' : 'eye-outline'} size={20} color={theme.colors.textSecondary} />
          </Pressable>
        )}
      </View>
      {!!message && (
        <View style={styles.messageRow}>
          {tone !== 'neutral' && (
            <Ionicons
              name={tone === 'success' ? 'checkmark-circle' : 'alert-circle'}
              size={14}
              color={tone === 'success' ? theme.colors.success : theme.colors.danger}
            />
          )}
          <Text style={[styles.message, tone === 'success' && styles.success, tone === 'danger' && styles.danger]}>{message}</Text>
        </View>
      )}
    </View>
  );
});

export default Field;

const styles = StyleSheet.create({
  wrap: { marginBottom: 16 },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '600', marginBottom: 8 },
  optional: { color: theme.colors.textMuted, fontWeight: '400', fontSize: 13 },
  shell: {
    minHeight: 54,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: theme.colors.border,
    borderRadius: theme.radius.small,
    backgroundColor: theme.colors.background,
  },
  focused: { borderColor: theme.colors.secondary, backgroundColor: theme.colors.surface },
  invalid: { borderColor: theme.colors.danger },
  // El contorno del campo ya indica el foco; se quita el anillo propio del navegador.
  input: { flex: 1, minWidth: 0, minHeight: 52, color: theme.colors.text, fontSize: 16, paddingVertical: 0, outlineWidth: 0 },
  eye: { width: 40, height: 44, alignItems: 'center', justifyContent: 'center', marginRight: -8 },
  messageRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 7 },
  message: { flex: 1, color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18 },
  success: { color: theme.colors.success },
  danger: { color: theme.colors.danger },
});
