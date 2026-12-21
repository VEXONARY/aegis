import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { ReactNode, useEffect, useState } from 'react';
import { Keyboard, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BrandLockup, BrandMark } from '@/components/Brand';
import { theme } from '@/theme';

type Props = {
  title: string;
  subtitle?: ReactNode;
  /** Texto pequeño encima del título, por ejemplo «Paso 1 de 2». */
  eyebrow?: string;
  /** Logo pequeño, para pantallas con muchos campos. */
  compact?: boolean;
  /** Enlaces al pie de la hoja. */
  footer?: ReactNode;
  /** Muestra la flecha para volver a la pantalla anterior. */
  back?: boolean;
  /** Tocar fuera de la hoja (zona del logo) también vuelve atrás. */
  backdropBack?: boolean;
  children: ReactNode;
};

function useKeyboardOpen() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', () => setOpen(true));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setOpen(false));
    return () => { show.remove(); hide.remove(); };
  }, []);
  return open;
}

/** Esqueleto de las pantallas de acceso: logo arriba y formulario en una hoja inferior. */
export default function AuthSheet({ title, subtitle, eyebrow, compact = false, footer, back = false, backdropBack = false, children }: Props) {
  const keyboardOpen = useKeyboardOpen();
  const { width } = useWindowDimensions();
  const wide = width >= 600;
  const small = compact;

  function goBack() {
    if (router.canGoBack()) router.back();
    else router.replace('/welcome');
  }

  function onBackdrop() {
    // Con el teclado abierto, el primer toque fuera solo lo cierra.
    if (keyboardOpen) Keyboard.dismiss();
    else if (backdropBack) goBack();
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} bounces={false}>
          {back && (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Volver"
              hitSlop={10}
              onPress={goBack}
              style={styles.back}
            >
              <Ionicons name="chevron-back" size={24} color={theme.colors.text} />
            </Pressable>
          )}
          <Pressable
            onPress={onBackdrop}
            accessible={false}
            style={[styles.brand, small && styles.brandSmall, keyboardOpen && styles.brandKeyboard]}
          >
            {keyboardOpen ? <BrandMark size={34} /> : <BrandLockup size={small ? 100 : 172} />}
          </Pressable>
          <SafeAreaView edges={['bottom']} style={[styles.sheet, wide && styles.sheetWide, keyboardOpen && styles.sheetKeyboard]}>
            {!keyboardOpen && <View style={styles.handle} />}
            {!!eyebrow && <Text style={styles.eyebrow}>{eyebrow}</Text>}
            <Text style={styles.title} accessibilityRole="header">{title}</Text>
            {!!subtitle && <Text style={styles.subtitle}>{subtitle}</Text>}
            <View style={[styles.body, keyboardOpen && styles.bodyKeyboard]}>{children}</View>
            {!!footer && <View style={styles.footer}>{footer}</View>}
          </SafeAreaView>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  scroll: { flexGrow: 1 },
  back: { position: 'absolute', top: 8, left: 12, zIndex: 1, width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  brand: { flexGrow: 1, minHeight: 220, alignItems: 'center', justifyContent: 'center', paddingVertical: 28 },
  brandSmall: { minHeight: 140, paddingVertical: 18 },
  brandKeyboard: { flexGrow: 0, minHeight: 48, paddingVertical: 6 },
  sheet: {
    width: '100%',
    maxWidth: 480,
    alignSelf: 'center',
    paddingHorizontal: 22,
    paddingTop: 12,
    paddingBottom: 18,
    backgroundColor: theme.colors.surface,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    borderWidth: 1,
    borderBottomWidth: 0,
    borderColor: theme.colors.border,
  },
  sheetKeyboard: { paddingTop: 10, paddingBottom: 10, borderTopLeftRadius: 22, borderTopRightRadius: 22 },
  sheetWide: { borderRadius: 28, borderBottomWidth: 1, marginBottom: 24 },
  handle: { width: 36, height: 4, borderRadius: 2, backgroundColor: theme.colors.borderStrong, alignSelf: 'center', marginBottom: 18 },
  eyebrow: { color: theme.colors.secondary, fontSize: 13, fontWeight: '700', marginBottom: 4 },
  title: { color: theme.colors.text, ...theme.type.title },
  subtitle: { color: theme.colors.textSecondary, ...theme.type.small, marginTop: 6 },
  body: { marginTop: 20 },
  bodyKeyboard: { marginTop: 12 },
  footer: { marginTop: 6, alignItems: 'center' },
});
