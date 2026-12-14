import { Image, StyleSheet, View } from 'react-native';

const mark = require('@/assets/aegis.png');
const wordmark = require('@/assets/Aegis_tipografia.png');
const glowImage = require('@/assets/images/aegis-glow.png');

/** Símbolo de Aegis. Con `glow` se dibuja sobre un halo violeta. */
export function BrandMark({ size = 40, glow = false }: { size?: number; glow?: boolean }) {
  return (
    <View style={[styles.markWrap, { width: size, height: size }]} accessibilityRole="image" accessibilityLabel="Aegis">
      {glow && <Image source={glowImage} style={[styles.halo, { width: size * 1.9, height: size * 1.9 }]} resizeMode="contain" />}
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
  halo: { position: 'absolute' },
  lockup: { alignItems: 'center' },
});
