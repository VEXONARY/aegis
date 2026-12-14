import { StyleSheet, Switch, Text, View } from 'react-native';

import { theme } from '@/theme';

export default function SwitchRow({ label, detail, value, onChange }: { label: string; detail?: string; value: boolean; onChange: (value: boolean) => void }) {
  return (
    <View style={styles.row}>
      <View style={styles.copy}>
        <Text style={styles.label}>{label}</Text>
        {!!detail && <Text style={styles.detail}>{detail}</Text>}
      </View>
      <Switch
        value={value}
        onValueChange={onChange}
        accessibilityLabel={label}
        trackColor={{ true: theme.colors.primary, false: theme.colors.borderStrong }}
        thumbColor={value ? theme.colors.white : theme.colors.textSecondary}
        // En navegador react-native-web usa su propio color si no se indica este.
        {...({ activeThumbColor: theme.colors.white } as object)}
      />
    </View>
  );
}

/** Opciones que facilitan recuperar una copia en un servidor distinto. */
export function RestoreOptions({ noOwner, noPrivileges, onNoOwner, onNoPrivileges }: {
  noOwner: boolean; noPrivileges: boolean; onNoOwner: (value: boolean) => void; onNoPrivileges: (value: boolean) => void;
}) {
  return (
    <View style={styles.restore}>
      <Text style={styles.restoreTitle}>Si recuperas la copia en otro servidor</Text>
      <SwitchRow label="Adaptar el dueño de los datos" detail="Los datos quedan a nombre del usuario del nuevo servidor." value={noOwner} onChange={onNoOwner} />
      <SwitchRow label="No copiar los permisos" detail="Evita errores si el otro servidor tiene usuarios distintos." value={noPrivileges} onChange={onNoPrivileges} />
    </View>
  );
}

const styles = StyleSheet.create({
  row: { minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 8 },
  copy: { flex: 1 },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '600' },
  detail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 17, marginTop: 2 },
  restore: { marginTop: 18, paddingTop: 16, paddingBottom: 6, borderTopWidth: 1, borderTopColor: theme.colors.border },
  restoreTitle: { color: theme.colors.text, fontSize: 15, fontWeight: '600', marginBottom: 4 },
});
