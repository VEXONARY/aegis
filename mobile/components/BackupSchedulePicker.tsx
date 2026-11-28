import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { theme } from '@/theme';

const presets = [
  { key: 'manual', title: 'Solo cuando yo decida', value: '' },
  { key: 'daily', title: 'Cada día', detail: '03:00', value: '0 3 * * *' },
  { key: 'weekly', title: 'Cada semana', detail: 'Domingo · 03:00', value: '0 3 * * 0' },
] as const;

type Props = { value: string; onChange: (value: string) => void };

export default function BackupSchedulePicker({ value, onChange }: Props) {
  const [customMode, setCustomMode] = useState(false);
  const matchingPreset = presets.find((option) => option.value === value);
  const selected = customMode || !matchingPreset ? 'custom' : matchingPreset.key;

  function selectPreset(option: (typeof presets)[number]) {
    setCustomMode(false);
    onChange(option.value);
  }

  return (
    <View>
      <Text style={styles.sectionTitle}>¿Cuándo hacer copias?</Text>
      <Text style={styles.subtitle}>Puedes crear copias manualmente o dejar que Aegis se encargue.</Text>
      <View style={styles.options}>
        {presets.map((option) => {
          const active = selected === option.key;
          return (
            <Pressable
              key={option.key}
              accessibilityRole="radio"
              accessibilityState={{ selected: active }}
              onPress={() => selectPreset(option)}
              style={({ pressed }) => [styles.option, active && styles.optionActive, pressed && styles.pressed]}
            >
              <View style={[styles.radio, active && styles.radioActive]}>
                {active && <View style={styles.radioDot} />}
              </View>
              <View style={styles.optionCopy}>
                <Text style={[styles.optionTitle, active && styles.optionTitleActive]}>{option.title}</Text>
                {'detail' in option && <Text style={styles.optionDetail}>{option.detail}</Text>}
              </View>
            </Pressable>
          );
        })}
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: selected === 'custom' }}
        onPress={() => setCustomMode(true)}
        style={styles.customToggle}
      >
        <Text style={styles.customToggleText}>{selected === 'custom' ? 'Horario personalizado' : 'Elegir otro horario'}</Text>
      </Pressable>
      {selected === 'custom' && (
        <View style={styles.customBox}>
          <Text style={styles.label}>Horario personalizado</Text>
          <TextInput
            value={value}
            onChangeText={onChange}
            placeholder="30 3 * * *"
            placeholderTextColor={theme.colors.textMuted}
            style={styles.input}
            autoCapitalize="none"
            autoCorrect={false}
            accessibilityLabel="Horario personalizado"
          />
          <Text style={styles.hint}>Usa el formato avanzado de cinco campos. Por ejemplo, 30 3 * * * significa cada día a las 03:30.</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  sectionTitle: { color: theme.colors.text, fontSize: 18, lineHeight: 24, fontWeight: '700' },
  subtitle: { color: theme.colors.textSecondary, fontSize: 14, lineHeight: 20, marginTop: 5, marginBottom: 12 },
  options: { gap: 9 },
  option: {
    minHeight: 58,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: theme.radius.medium,
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.border,
  },
  optionActive: { backgroundColor: theme.colors.surfaceSoft, borderColor: theme.colors.primary },
  radio: { width: 20, height: 20, borderRadius: 10, borderWidth: 1.5, borderColor: theme.colors.textMuted, alignItems: 'center', justifyContent: 'center' },
  radioActive: { borderColor: theme.colors.primary },
  radioDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.primary },
  optionCopy: { flex: 1, marginLeft: 11 },
  optionTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '600' },
  optionTitleActive: { color: theme.colors.primaryDark },
  optionDetail: { color: theme.colors.textSecondary, fontSize: 12, marginTop: 3 },
  pressed: { opacity: 0.82 },
  customToggle: { minHeight: 44, alignSelf: 'flex-start', justifyContent: 'center', paddingRight: 12 },
  customToggleText: { color: theme.colors.primary, fontSize: 13, fontWeight: '700' },
  customBox: { backgroundColor: theme.colors.surface, borderRadius: theme.radius.medium, padding: 15, borderWidth: 1, borderColor: theme.colors.border },
  label: { color: theme.colors.text, fontSize: 13, fontWeight: '700', marginBottom: 7 },
  input: { minHeight: 48, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surfaceRaised, borderRadius: theme.radius.small, paddingHorizontal: 13, color: theme.colors.text, fontSize: 15 },
  hint: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 18, marginTop: 7 },
});
