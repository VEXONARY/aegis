import { StyleSheet, View } from 'react-native';

import AppButton from '@/components/AppButton';
import Notice from '@/components/Notice';
import { friendlyConnectionProblem, technicalDetail } from '@/services/messages';
import { theme } from '@/theme';

export type ConnectionCheckResult =
  | { ok: true; latency?: number | null; version?: string | null }
  | { ok: false; detail?: string | null; message?: string };

type Props = { result: ConnectionCheckResult | null; testing: boolean; onTest: () => void; disabled?: boolean };

/** Botón para probar la conexión y su resultado explicado en palabras simples. */
export default function ConnectionCheck({ result, testing, onTest, disabled }: Props) {
  let notice = null;
  if (result?.ok) {
    const speed = result.latency != null ? ` Respondió en ${result.latency} ms.` : '';
    notice = <Notice tone="success" title="¡Conexión correcta!" message={`Aegis pudo entrar a tu base.${speed}`} details={result.version ? `PostgreSQL ${result.version}` : undefined} />;
  } else if (result) {
    const friendly = result.message ?? friendlyConnectionProblem(result.detail);
    notice = <Notice tone="danger" title="No pudimos conectar" message={friendly} details={technicalDetail(result.detail, friendly)} />;
  }
  return (
    <View style={styles.wrap}>
      <AppButton title="Probar conexión" loadingTitle="Probando…" icon="pulse-outline" variant="secondary" loading={testing} disabled={disabled} onPress={onTest} />
      {notice && <View style={styles.result}>{notice}</View>}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 4, marginBottom: theme.spacing.md },
  result: { marginTop: 12 },
});
