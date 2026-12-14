import { Image, StyleSheet, View } from 'react-native';

import { theme } from '@/theme';

const mark = require('@/assets/aegis.png');
const wordmark = require('@/assets/Aegis_tipografia.png');

/** Símbolo de Aegis. Con `glow` se dibuja sobre un halo violeta. */
export function BrandMark({ size = 40, glow = false }: { size?: number; glow?: boolean }) {
  return (
    <View style={[styles.markWrap, { width: size, height: size }]} accessibilityRole="image" accessibilityLabel="Aegis">
      {glow && <View style={[styles.halo, { width: size * 1.25, height: size * 1.25, borderRadius: size }]} />}
      {glow && <View style={[styles.haloInner, { width: size * 0.85, height: size * 0.85, borderRadius: size }]} />}
      <Image source={mark} style={{ width: size, height: size }} resizeMode="contain" />
    </View>
  );
}

/** Logotipo completo: símbolo y nombre. */
export function BrandLockup({ size = 120 }: { size?: number }) {
  return (
    <View style={styles.lockup} accessibilityRole="image" accessibilityLabel="Aegis">
      <BrandMark size={size} glow />
      <Image source={wordmark} style={{ width: size * 1.05, height: size * 0.39, marginTop: size * 0.12 }} resizeMode="contain" />
    </View>
  );
}

const styles = StyleSheet.create({
  markWrap: { alignItems: 'center', justifyContent: 'center' },
  halo: { position: 'absolute', backgroundColor: theme.colors.primary, opacity: 0.16 },
  haloInner: { position: 'absolute', backgroundColor: theme.colors.secondary, opacity: 0.14 },
  lockup: { alignItems: 'center' },
});
