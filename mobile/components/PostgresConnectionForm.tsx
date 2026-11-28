import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import type { PostgresConnectionFields } from '@/services/projects';
import { theme } from '@/theme';

export const SSL_MODES = ['disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full'] as const;

type Props = {
  value: PostgresConnectionFields;
  onChange: (next: PostgresConnectionFields) => void;
  passwordLabel?: string;
  passwordPlaceholder?: string;
  passwordHint?: string;
  showPasswordHint?: boolean;
};

export function defaultPostgresConnectionFields(): PostgresConnectionFields {
  return {
    host: '',
    port: '5432',
    maintenance_db: '',
    username: '',
    password: '',
    sslmode: 'prefer',
  };
}

export default function PostgresConnectionForm({
  value,
  onChange,
  passwordLabel = 'Contraseña',
  passwordPlaceholder = 'Contraseña',
  passwordHint,
  showPasswordHint,
}: Props) {
  const [showPassword, setShowPassword] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  function patch<K extends keyof PostgresConnectionFields>(key: K, next: PostgresConnectionFields[K]) {
    onChange({ ...value, [key]: next });
  }

  return (
    <View style={styles.container}>
      <Text style={styles.sectionTitle}>Datos de conexión</Text>
      <Text style={styles.intro}>Usa los datos que te dio tu proveedor. Se guardan cifrados.</Text>

      <Text style={styles.label}>Servidor <Text style={styles.required}>*</Text></Text>
      <TextInput
        value={value.host}
        onChangeText={(text) => patch('host', text)}
        placeholder="ej. db.midominio.com"
        placeholderTextColor={theme.colors.textMuted}
        style={styles.input}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="url"
        textContentType="URL"
        accessibilityLabel="Servidor PostgreSQL"
      />

      <Text style={styles.label}>Nombre de la base <Text style={styles.required}>*</Text></Text>
      <TextInput
        value={value.maintenance_db}
        onChangeText={(text) => patch('maintenance_db', text)}
        placeholder="ej. inventario"
        placeholderTextColor={theme.colors.textMuted}
        style={styles.input}
        autoCapitalize="none"
        autoCorrect={false}
        accessibilityLabel="Nombre de la base de datos"
      />

      <Text style={styles.label}>Usuario</Text>
      <TextInput
        value={value.username}
        onChangeText={(text) => patch('username', text)}
        placeholder="Tu usuario de base de datos"
        placeholderTextColor={theme.colors.textMuted}
        style={styles.input}
        autoCapitalize="none"
        autoCorrect={false}
        textContentType="username"
        accessibilityLabel="Usuario de base de datos"
      />

      <Text style={styles.label}>{passwordLabel}</Text>
      <View style={styles.passwordRow}>
        <TextInput
          value={value.password}
          onChangeText={(text) => patch('password', text)}
          placeholder={passwordPlaceholder}
          placeholderTextColor={theme.colors.textMuted}
          style={[styles.input, styles.passwordInput]}
          autoCapitalize="none"
          autoCorrect={false}
          secureTextEntry={!showPassword}
          textContentType="password"
          accessibilityLabel={passwordLabel}
        />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
          accessibilityState={{ selected: showPassword }}
          onPress={() => setShowPassword((visible) => !visible)}
          style={styles.reveal}
          hitSlop={4}
        >
          <Ionicons name={showPassword ? 'eye-off-outline' : 'eye-outline'} size={21} color={theme.colors.primary} />
        </Pressable>
      </View>
      {!!(showPasswordHint && passwordHint) && <Text style={styles.helper}>{passwordHint}</Text>}

      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: showAdvanced }}
        onPress={() => setShowAdvanced((expanded) => !expanded)}
        style={styles.advancedToggle}
      >
        <Text style={styles.advancedText}>{showAdvanced ? 'Ocultar opciones avanzadas' : 'Más opciones'}</Text>
        <Ionicons name={showAdvanced ? 'chevron-up' : 'chevron-down'} size={18} color={theme.colors.primary} />
      </Pressable>

      {showAdvanced && (
        <View style={styles.advancedPanel}>
          <Text style={styles.label}>Puerto</Text>
          <TextInput
            value={value.port}
            onChangeText={(text) => patch('port', text.replace(/[^0-9]/g, ''))}
            placeholder="5432"
            placeholderTextColor={theme.colors.textMuted}
            style={styles.input}
            keyboardType="number-pad"
            accessibilityLabel="Puerto del servidor"
          />
          <Text style={[styles.label, styles.sslLabel]}>Seguridad de la conexión (SSL)</Text>
          <View style={styles.sslOptions} accessibilityRole="radiogroup" accessibilityLabel="Seguridad de la conexión">
            {SSL_MODES.map((mode) => {
              const selected = value.sslmode === mode;
              return (
                <Pressable
                  key={mode}
                  onPress={() => patch('sslmode', mode)}
                  style={({ pressed }) => [styles.sslOption, selected && styles.sslOptionSelected, pressed && styles.pressed]}
                  accessibilityRole="radio"
                  accessibilityState={{ selected }}
                  accessibilityLabel={mode}
                >
                  <Text style={[styles.sslOptionText, selected && styles.sslOptionTextSelected]}>{mode}</Text>
                </Pressable>
              );
            })}
          </View>
          <Text style={styles.helper}>Si tu proveedor indicó una configuración SSL específica, selecciónala aquí.</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { marginTop: theme.spacing.xl },
  sectionTitle: { color: theme.colors.text, fontSize: 18, fontWeight: '700' },
  intro: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 5, marginBottom: 4 },
  label: { color: theme.colors.text, fontSize: 13, fontWeight: '700', marginTop: 16, marginBottom: 7 },
  required: { color: theme.colors.danger },
  input: { minHeight: 52, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, borderRadius: theme.radius.small, paddingHorizontal: 14, color: theme.colors.text, fontSize: 15 },
  passwordRow: { flexDirection: 'row', alignItems: 'center' },
  passwordInput: { flex: 1, paddingRight: 52 },
  reveal: { width: 48, height: 48, marginLeft: -48, alignItems: 'center', justifyContent: 'center' },
  helper: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 18, marginTop: 7 },
  advancedToggle: { minHeight: 48, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 4, paddingRight: 10 },
  advancedText: { color: theme.colors.primary, fontSize: 14, fontWeight: '700' },
  advancedPanel: { backgroundColor: theme.colors.surfaceRaised, borderRadius: theme.radius.medium, padding: 15, borderWidth: 1, borderColor: theme.colors.border },
  sslLabel: { marginTop: 18 },
  sslOptions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  sslOption: { minHeight: 44, paddingHorizontal: 12, borderRadius: theme.radius.small, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' },
  sslOptionSelected: { backgroundColor: theme.colors.primary, borderColor: theme.colors.primary },
  sslOptionText: { color: theme.colors.textSecondary, fontSize: 12, fontWeight: '600' },
  sslOptionTextSelected: { color: theme.colors.white },
  pressed: { opacity: 0.8 },
});
