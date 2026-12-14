import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import Field from '@/components/Field';
import { describeSchedule, SCHEDULE_PRESETS } from '@/services/schedule';
import { theme } from '@/theme';

type Props = { value: string; onChange: (value: string) => void };

export default function BackupSchedulePicker({ value, onChange }: Props) {
  const matching = SCHEDULE_PRESETS.find((option) => option.value === value);
  const [customMode, setCustomMode] = useState(!matching);
  const selected = customMode || !matching ? 'custom' : matching.key;

  return (
    <View>
      <Text style={styles.title}>Copias automáticas</Text>
      <Text style={styles.subtitle}>Elige cada cuánto quieres que Aegis guarde una copia por ti. Puedes cambiarlo cuando quieras.</Text>
      <View style={styles.options} accessibilityRole="radiogroup">
        {SCHEDULE_PRESETS.map((option) => {
          const active = selected === option.key;
          return (
            <Pressable
              key={option.key}
              accessibilityRole="radio"
              accessibilityState={{ selected: active }}
              onPress={() => { setCustomMode(false); onChange(option.value); }}
              style={({ pressed }) => [styles.option, active && styles.optionActive, pressed && styles.pressed]}
            >
              <View style={[styles.radio, active && styles.radioActive]}>{active && <View style={styles.radioDot} />}</View>
              <View style={styles.optionCopy}>
                <Text style={[styles.optionTitle, active && styles.optionTitleActive]}>{option.title}</Text>
                <Text style={styles.optionDetail}>{option.detail}</Text>
              </View>
            </Pressable>
          );
        })}
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: selected === 'custom' }}
        onPress={() => setCustomMode((current) => (matching ? !current : true))}
        style={styles.advancedToggle}
      >
        <Ionicons name="options-outline" size={16} color={theme.colors.secondary} />
        <Text style={styles.advancedText}>{selected === 'custom' ? 'Usando un horario avanzado' : 'Necesito otro horario'}</Text>
      </Pressable>
      {selected === 'custom' && (
        <View style={styles.customBox}>
          <Field
            label="Horario avanzado"
            value={value}
            onChangeText={onChange}
            placeholder="30 3 * * *"
            hint={value.trim() ? `Se entiende como: ${describeSchedule(value)}.` : 'Escribe minuto, hora, día del mes, mes y día de la semana. Ejemplo: 30 3 * * * es todos los días a las 03:30.'}
          />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  title: { color: theme.colors.text, ...theme.type.heading },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.small, marginTop: 4, marginBottom: 14 },
  options: { gap: 8 },
  option: {
    minHeight: 60,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: theme.radius.medium,
    backgroundColor: theme.colors.background,
    borderWidth: 1,
    borderColor: theme.colors.border,
  },
  optionActive: { backgroundColor: theme.colors.primarySoft, borderColor: theme.colors.primary },
  radio: { width: 20, height: 20, borderRadius: 10, borderWidth: 2, borderColor: theme.colors.textMuted, alignItems: 'center', justifyContent: 'center' },
  radioActive: { borderColor: theme.colors.secondary },
  radioDot: { width: 9, height: 9, borderRadius: 5, backgroundColor: theme.colors.secondary },
  optionCopy: { flex: 1, marginLeft: 12 },
  optionTitle: { color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  optionTitleActive: { color: theme.colors.white },
  optionDetail: { color: theme.colors.textSecondary, fontSize: 13, marginTop: 2 },
  pressed: { opacity: 0.8 },
  advancedToggle: { minHeight: 44, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 6, paddingRight: 12 },
  advancedText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  customBox: { backgroundColor: theme.colors.background, borderRadius: theme.radius.medium, paddingHorizontal: 14, paddingTop: 14, borderWidth: 1, borderColor: theme.colors.border },
});
