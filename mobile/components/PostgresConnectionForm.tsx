import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import Field from '@/components/Field';
import Notice from '@/components/Notice';
import type { PostgresConnectionFields } from '@/services/projects';
import { theme } from '@/theme';

export const SSL_OPTIONS = [
  { value: 'prefer', title: 'Automática', detail: 'Cifra la conexión cuando el servidor lo permite. Recomendada.' },
  { value: 'require', title: 'Siempre cifrada', detail: 'Solo conecta si la conexión se puede cifrar.' },
  { value: 'verify-ca', title: 'Cifrada con certificado', detail: 'Además comprueba el certificado del servidor.' },
  { value: 'verify-full', title: 'Verificación completa', detail: 'Comprueba el certificado y el nombre del servidor.' },
  { value: 'allow', title: 'Cifrado opcional', detail: 'Intenta primero sin cifrar.' },
  { value: 'disable', title: 'Sin cifrar', detail: 'Úsala solo dentro de una red privada de confianza.' },
] as const;

export type ConnectionErrors = Partial<Record<'host' | 'maintenance_db' | 'port' | 'sslmode', string>>;

type Props = {
  value: PostgresConnectionFields;
  onChange: (next: PostgresConnectionFields) => void;
  errors?: ConnectionErrors;
  runner?: 'server' | 'device';
  passwordPlaceholder?: string;
  passwordHint?: string;
};

export function defaultPostgresConnectionFields(): PostgresConnectionFields {
  return { host: '', port: '5432', maintenance_db: '', username: '', password: '', sslmode: 'prefer' };
}

/** Revisa los datos mínimos y devuelve mensajes claros por campo. */
export function validateConnection(value: PostgresConnectionFields, runner: 'server' | 'device' = 'server'): ConnectionErrors {
  const errors: ConnectionErrors = {};
  if (!value.host.trim()) errors.host = 'Escribe la dirección del servidor.';
  else if (/\s/.test(value.host.trim())) errors.host = 'La dirección no puede tener espacios.';
  if (!value.maintenance_db.trim()) errors.maintenance_db = 'Escribe el nombre de la base.';
  const port = Number(value.port);
  if (!value.port.trim() || !Number.isInteger(port) || port < 1 || port > 65535) errors.port = 'Usa un número entre 1 y 65535. Normalmente es 5432.';
  if (runner === 'device' && (value.sslmode === 'verify-ca' || value.sslmode === 'verify-full')) {
    errors.sslmode = 'El teléfono necesita un certificado raíz configurado para verificar el servidor.';
  }
  return errors;
}

export default function PostgresConnectionForm({ value, onChange, errors = {}, runner = 'server', passwordPlaceholder = 'Contraseña de la base', passwordHint }: Props) {
  const [showAdvanced, setShowAdvanced] = useState(Boolean(errors.port) || value.port !== '5432' || value.sslmode !== 'prefer');
  const sslOptions = runner === 'device'
    ? SSL_OPTIONS.filter((option) => option.value !== 'verify-ca' && option.value !== 'verify-full')
    : SSL_OPTIONS;

  function patch<K extends keyof PostgresConnectionFields>(key: K, next: PostgresConnectionFields[K]) {
    onChange({ ...value, [key]: next });
  }

  const ssl = SSL_OPTIONS.find((option) => option.value === value.sslmode) ?? SSL_OPTIONS[0];

  return (
    <View>
      <Field
        label="Dirección del servidor"
        icon="globe-outline"
        value={value.host}
        onChangeText={(text) => patch('host', text.trim())}
        placeholder="db.miempresa.com"
        keyboardType="url"
        textContentType="URL"
        error={errors.host}
        hint="Te la da tu proveedor de hosting o quien administra la base."
      />
      <Field
        label="Nombre de la base"
        icon="server-outline"
        value={value.maintenance_db}
        onChangeText={(text) => patch('maintenance_db', text)}
        placeholder="ventas"
        error={errors.maintenance_db}
      />
      <Field
        label="Usuario"
        icon="person-outline"
        value={value.username}
        onChangeText={(text) => patch('username', text)}
        placeholder="postgres"
        textContentType="username"
        optional
      />
      <Field
        label="Contraseña"
        icon="key-outline"
        value={value.password}
        onChangeText={(text) => patch('password', text)}
        placeholder={passwordPlaceholder}
        secure
        textContentType="password"
        hint={passwordHint}
        optional={!passwordHint}
      />

      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: showAdvanced }}
        onPress={() => setShowAdvanced((expanded) => !expanded)}
        style={styles.toggle}
      >
        <Ionicons name={showAdvanced ? 'chevron-up' : 'chevron-down'} size={18} color={theme.colors.secondary} />
        <Text style={styles.toggleText}>{showAdvanced ? 'Ocultar ajustes avanzados' : 'Ajustes avanzados'}</Text>
        {!showAdvanced && <Text style={styles.toggleSummary}>Puerto {value.port || '5432'}, {ssl.title.toLowerCase()}</Text>}
      </Pressable>

      {showAdvanced && (
        <View style={styles.panel}>
          <Field
            label="Puerto"
            value={value.port}
            onChangeText={(text) => patch('port', text.replace(/[^0-9]/g, ''))}
            placeholder="5432"
            keyboardType="number-pad"
            maxLength={5}
            error={errors.port}
            hint="Déjalo en 5432 si nadie te indicó otro."
          />
          <Text style={styles.label}>Seguridad de la conexión</Text>
          {runner === 'device' && (value.sslmode === 'verify-ca' || value.sslmode === 'verify-full') && (
            <Notice tone="warning" icon="shield-outline" title="Falta un certificado raíz" message="Este Android todavía no tiene una CA configurada para validar ese modo. Elige una opción disponible mientras se incorpora esa configuración." />
          )}
          <View style={styles.sslList} accessibilityRole="radiogroup" accessibilityLabel="Seguridad de la conexión">
            {sslOptions.map((option) => {
              const selected = value.sslmode === option.value;
              return (
                <Pressable
                  key={option.value}
                  onPress={() => patch('sslmode', option.value)}
                  accessibilityRole="radio"
                  accessibilityState={{ selected }}
                  style={({ pressed }) => [styles.sslOption, selected && styles.sslSelected, pressed && styles.pressed]}
                >
                  <View style={[styles.radio, selected && styles.radioActive]}>{selected && <View style={styles.radioDot} />}</View>
                  <View style={styles.sslCopy}>
                    <Text style={styles.sslTitle}>{option.title}</Text>
                    <Text style={styles.sslDetail}>{option.detail}</Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
          {errors.sslmode && <Text style={styles.error}>{errors.sslmode}</Text>}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  toggle: { minHeight: 46, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 7, alignSelf: 'flex-start' },
  toggleText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  toggleSummary: { color: theme.colors.textMuted, fontSize: 13 },
  panel: { marginTop: 6, padding: 14, paddingBottom: 6, borderRadius: theme.radius.medium, backgroundColor: theme.colors.background, borderWidth: 1, borderColor: theme.colors.border },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '600', marginBottom: 8 },
  sslList: { gap: 6, marginBottom: 10 },
  sslOption: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: theme.radius.small, borderWidth: 1, borderColor: theme.colors.border },
  sslSelected: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primarySoft },
  radio: { width: 18, height: 18, borderRadius: 9, borderWidth: 2, borderColor: theme.colors.textMuted, alignItems: 'center', justifyContent: 'center' },
  radioActive: { borderColor: theme.colors.secondary },
  radioDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: theme.colors.secondary },
  sslCopy: { flex: 1 },
  sslTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '600' },
  sslDetail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 2 },
  error: { color: theme.colors.danger, fontSize: 12, marginBottom: 8 },
  pressed: { opacity: 0.8 },
});
