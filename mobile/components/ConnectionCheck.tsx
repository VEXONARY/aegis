import { StyleSheet, View } from 'react-native';

import AppButton from '@/components/AppButton';
import Notice from '@/components/Notice';
import { friendlyConnectionProblem, technicalDetail } from '@/services/messages';
import { theme } from '@/theme';

export type ConnectionCheckResult =
  | { ok: true; latency?: number | null; version?: string | null; detail?: string | null }
  | { ok: false; detail?: string | null; message?: string };

type Props = { result: ConnectionCheckResult | null; testing: boolean; onTest: () => void; disabled?: boolean; executor?: 'server' | 'device' };

/** El servidor responde ok sin verificar cuando le falta la herramienta de prueba. */
function isSkipped(detail?: string | null) {
  return /omitid|skipp/i.test(detail ?? '');
}

/** Botón para probar la conexión y su resultado explicado en palabras simples. */
export default function ConnectionCheck({ result, testing, onTest, disabled, executor = 'server' }: Props) {
  let notice = null;
  if (result?.ok && isSkipped(result.detail)) {
    notice = <Notice tone="warning" title="No pudimos comprobarla" message="El servidor de Aegis no tiene lo necesario para probar conexiones. Puedes guardar la base igualmente: la primera copia confirmará si los datos son correctos." details={result.detail ?? undefined} />;
  } else if (result?.ok) {
    const speed = result.latency != null ? ` Respondió en ${result.latency} ms.` : '';
    const actor = executor === 'device' ? 'Este Android pudo entrar a tu base.' : 'Aegis pudo entrar a tu base.';
    notice = <Notice tone="success" title="¡Conexión correcta!" message={`${actor}${speed}`} details={result.version ? `PostgreSQL ${result.version}` : undefined} />;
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
