import { router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, Image, Platform, Pressable, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { api } from '@/services/api';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const mark = require('@/assets/aegis.png');
const wordmark = require('@/assets/Aegis_tipografia.png');
const glowImage = require('@/assets/images/aegis-glow.png');

const SIZE = 190;
const native = Platform.OS !== 'web';

// La animación se ve una vez por arranque; al volver aquí el logo ya está armado.
let played = false;

export default function WelcomeScreen() {
  const { server } = useSession();
  const [start] = useState(() => (played ? 1 : 0));
  const glow = useRef(new Animated.Value(start)).current;
  const symbol = useRef(new Animated.Value(start)).current;
  const word = useRef(new Animated.Value(start)).current;
  const actions = useRef(new Animated.Value(start)).current;
  const [done, setDone] = useState(played);
  const [publicRegistrationEnabled, setPublicRegistrationEnabled] = useState(false);
  const sequence = useRef<Animated.CompositeAnimation | null>(null);

  useEffect(() => {
    let mounted = true;
    if (!server) return () => { mounted = false; };
    void api.instanceInfo().then((info) => {
      if (mounted) setPublicRegistrationEnabled(info.public_registration_enabled);
    }).catch(() => undefined);
    return () => { mounted = false; };
  }, [server]);

  useEffect(() => {
    if (played) return;
    const timing = (value: Animated.Value, duration: number, easing = Easing.out(Easing.cubic)) =>
      Animated.timing(value, { toValue: 1, duration, easing, useNativeDriver: native });
    sequence.current = Animated.sequence([
      timing(glow, 450),
      timing(symbol, 520, Easing.out(Easing.back(1.4))),
      timing(word, 380),
      timing(actions, 320),
    ]);
    sequence.current.start(() => {
      played = true;
      setDone(true);
    });
    return () => sequence.current?.stop();
  }, [actions, glow, symbol, word]);

  function finish() {
    if (done) return;
    sequence.current?.stop();
    [glow, symbol, word, actions].forEach((value) => value.setValue(1));
    played = true;
    setDone(true);
  }

  const glowStyle = {
    opacity: glow,
    transform: [{ scale: glow.interpolate({ inputRange: [0, 1], outputRange: [0.4, 1] }) }],
  };
  const symbolStyle = {
    opacity: symbol,
    transform: [
      { scale: symbol.interpolate({ inputRange: [0, 1], outputRange: [0.6, 1] }) },
      { rotate: symbol.interpolate({ inputRange: [0, 1], outputRange: ['-20deg', '0deg'] }) },
    ],
  };
  const wordStyle = {
    opacity: word,
    transform: [{ translateY: word.interpolate({ inputRange: [0, 1], outputRange: [16, 0] }) }],
  };
  const actionsStyle = {
    opacity: actions,
    transform: [{ translateY: actions.interpolate({ inputRange: [0, 1], outputRange: [24, 0] }) }],
  };

  return (
    <SafeAreaView style={styles.safe}>
      <Pressable style={styles.stage} onPress={finish} accessible={false}>
        <View style={styles.logo} accessibilityRole="image" accessibilityLabel="Aegis">
          <Animated.Image source={glowImage} resizeMode="contain" style={[styles.glow, glowStyle]} />
          <Animated.Image source={mark} resizeMode="contain" style={[styles.mark, symbolStyle]} />
        </View>
        <Animated.View style={wordStyle}>
          <Image source={wordmark} resizeMode="contain" style={styles.word} />
        </Animated.View>
      </Pressable>
      <Animated.View style={[styles.actions, actionsStyle]} pointerEvents={done ? 'auto' : 'none'}>
        <AppButton
          title={server ? 'Iniciar sesión' : 'Conectar a mi servidor'}
          icon={server ? 'log-in-outline' : 'link-outline'}
          onPress={() => router.push(server ? '/login' : '/connect-server')}
        />
        {publicRegistrationEnabled && (
          <>
            <View style={styles.gap} />
            <AppButton title="Crear cuenta" icon="person-add-outline" variant="secondary" onPress={() => router.push('/register')} />
          </>
        )}
        {server && (
          <>
            <View style={styles.gap} />
            <AppButton title="Cambiar servidor" icon="swap-horizontal-outline" variant="quiet" onPress={() => router.push('/connect-server')} />
          </>
        )}
      </Animated.View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  stage: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  logo: { width: SIZE, height: SIZE, alignItems: 'center', justifyContent: 'center' },
  glow: { position: 'absolute', width: SIZE * 1.9, height: SIZE * 1.9 },
  mark: { width: SIZE, height: SIZE },
  word: { width: SIZE * 1.05, height: SIZE * 0.39, marginTop: SIZE * 0.14 },
  actions: { width: '100%', maxWidth: 480, alignSelf: 'center', paddingHorizontal: 22, paddingBottom: 120 },
  gap: { height: 18 },
});
