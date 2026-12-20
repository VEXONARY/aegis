import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

import { MIN_PASSWORD_LENGTH, passwordChecks } from '@/services/passwordRules';
import { theme } from '@/theme';

function Requirement({ met, text }: { met: boolean; text: string }) {
  return (
    <View style={styles.requirement} accessibilityLabel={`${text}: ${met ? 'cumplido' : 'pendiente'}`}>
      <Ionicons name={met ? 'checkmark-circle' : 'ellipse-outline'} size={16} color={met ? theme.colors.success : theme.colors.textMuted} />
      <Text style={[styles.requirementText, met && styles.requirementMet]}>{text}</Text>
    </View>
  );
}

/** Lista de requisitos de la contraseña nueva, marcados a medida que se cumplen. */
export default function PasswordRequirements({ password, confirmation }: { password: string; confirmation: string }) {
  if (!password && !confirmation) return null;

  const checks = passwordChecks(password);
  const matches = Boolean(confirmation) && password === confirmation;
  const lengthText = `Al menos ${MIN_PASSWORD_LENGTH} caracteres${password && !checks.length ? ` (llevas ${password.length})` : ''}`;
  return (
    <View style={styles.requirements}>
      <Requirement met={checks.length} text={lengthText} />
      <Requirement met={checks.lower && checks.upper} text="Una minúscula y una mayúscula" />
      <Requirement met={checks.digit} text="Un número" />
      <Requirement met={checks.special} text="Un carácter especial, como - _ . ! @ #" />
      {!!confirmation && <Requirement met={matches} text="Las contraseñas coinciden" />}
    </View>
  );
}

const styles = StyleSheet.create({
  requirements: { gap: 8, marginTop: -2, marginBottom: 20 },
  requirement: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  requirementText: { color: theme.colors.textMuted, fontSize: 13 },
  requirementMet: { color: theme.colors.success },
});
