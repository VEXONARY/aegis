import { ComponentRef, forwardRef, useImperativeHandle, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { theme } from '@/theme';

export type CodeBoxesHandle = { focus(): void };

type Props = {
  value: string;
  onChange: (value: string) => void;
  /** Se llama una vez cuando se completa el código. */
  onComplete?: (value: string) => void;
  length?: number;
  error?: string;
  autoFocus?: boolean;
  label?: string;
};

/** Código de N números en casillas. Un campo invisible recoge lo que se escribe o pega. */
const CodeBoxes = forwardRef<CodeBoxesHandle, Props>(function CodeBoxes(
  { value, onChange, onComplete, length = 6, error, autoFocus = false, label = 'Código' },
  ref,
) {
  const input = useRef<ComponentRef<typeof TextInput>>(null);
  const [focused, setFocused] = useState(false);
  useImperativeHandle(ref, () => ({ focus: () => input.current?.focus() }), []);

  function change(text: string) {
    const digits = text.replace(/[^0-9]/g, '').slice(0, length);
    if (digits === value) return;
    onChange(digits);
    if (digits.length === length && value.length !== length) onComplete?.(digits);
  }

  const active = Math.min(value.length, length - 1);
  return (
    <View style={styles.wrap}>
      <Pressable onPress={() => input.current?.focus()} style={styles.row} accessible={false}>
        {Array.from({ length }, (_, index) => (
          <View
            key={index}
            style={[
              styles.box,
              !!value[index] && styles.filled,
              focused && index === active && styles.current,
              !!error && styles.invalid,
            ]}
          >
            <Text style={styles.digit}>{value[index] ?? ''}</Text>
          </View>
        ))}
        <TextInput
          ref={input}
          value={value}
          onChangeText={change}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          keyboardType="number-pad"
          textContentType="oneTimeCode"
          autoComplete="one-time-code"
          maxLength={length}
          autoFocus={autoFocus}
          caretHidden
          selectionColor="transparent"
          accessibilityLabel={label}
          accessibilityHint={error || `${length} números`}
          style={styles.hidden}
        />
      </Pressable>
      {!!error && <Text style={styles.error} accessibilityLiveRegion="polite">{error}</Text>}
    </View>
  );
});

export default CodeBoxes;

const styles = StyleSheet.create({
  wrap: { marginBottom: 18 },
  row: { flexDirection: 'row', gap: 8 },
  box: {
    flex: 1,
    height: 54,
    borderRadius: theme.radius.small,
    borderWidth: 1,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.background,
    alignItems: 'center',
    justifyContent: 'center',
  },
  filled: { borderColor: theme.colors.borderStrong },
  current: { borderColor: theme.colors.secondary, backgroundColor: theme.colors.surfaceRaised },
  invalid: { borderColor: theme.colors.danger },
  digit: { color: theme.colors.text, fontSize: 22, fontWeight: '700' },
  // Cubre las casillas para recibir toques, pegado y autocompletado, sin verse.
  hidden: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, opacity: 0.01, color: 'transparent', fontSize: 1, outlineWidth: 0 },
  error: { color: theme.colors.danger, fontSize: 13, lineHeight: 18, marginTop: 8 },
});
