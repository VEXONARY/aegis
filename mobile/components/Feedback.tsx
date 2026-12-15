import { Ionicons } from '@expo/vector-icons';
import { createContext, PropsWithChildren, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { theme } from '@/theme';

export type Tone = 'success' | 'info' | 'warning' | 'danger';

type Toast = { id: number; tone: Tone; title: string; message?: string };
type ConfirmOptions = {
  title: string;
  message?: string;
  confirmLabel: string;
  cancelLabel?: string;
  destructive?: boolean;
  icon?: keyof typeof Ionicons.glyphMap;
};
type DialogState = ConfirmOptions & { resolve: (value: boolean) => void; alertOnly?: boolean };
export type ChoiceOption<T extends string> = {
  value: T;
  label: string;
  description?: string;
  icon?: keyof typeof Ionicons.glyphMap;
  /** Nombre corto que se muestra en lugar del icono, p. ej. «SQL». */
  tag?: string;
};
type ChooseOptions<T extends string> = {
  title: string;
  message?: string;
  icon?: keyof typeof Ionicons.glyphMap;
  /** Texto breve sobre el título (p. ej. de qué se trata); sustituye al icono. */
  label?: string;
  options: ChoiceOption<T>[];
  cancelLabel?: string;
};
type ChoiceState = ChooseOptions<string> & { resolve: (value: string | null) => void };

type FeedbackValue = {
  /** Aviso breve que desaparece solo. */
  notify: (tone: Tone, title: string, message?: string) => void;
  /** Pregunta antes de una acción importante. Resuelve true si la persona confirma. */
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  /** Mensaje que requiere que la persona lo lea y pulse «Entendido». */
  inform: (options: { title: string; message?: string; tone?: Tone; buttonLabel?: string }) => Promise<void>;
  /** Pide elegir una opción. Resuelve su valor, o null si la persona cancela. */
  choose: <T extends string>(options: ChooseOptions<T>) => Promise<T | null>;
};

export const toneStyle: Record<Tone, { color: string; soft: string; icon: keyof typeof Ionicons.glyphMap }> = {
  success: { color: theme.colors.success, soft: theme.colors.successSoft, icon: 'checkmark-circle' },
  info: { color: theme.colors.secondary, soft: theme.colors.accentSoft, icon: 'information-circle' },
  warning: { color: theme.colors.warning, soft: theme.colors.warningSoft, icon: 'alert-circle' },
  danger: { color: theme.colors.danger, soft: theme.colors.dangerSoft, icon: 'close-circle' },
};

const FeedbackContext = createContext<FeedbackValue | null>(null);

export function FeedbackProvider({ children }: PropsWithChildren) {
  const [toast, setToast] = useState<Toast | null>(null);
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [choice, setChoice] = useState<ChoiceState | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const notify = useCallback((tone: Tone, title: string, message?: string) => {
    if (timer.current) clearTimeout(timer.current);
    setToast({ id: Date.now(), tone, title, message });
    AccessibilityInfo.announceForAccessibility([title, message].filter(Boolean).join('. '));
    timer.current = setTimeout(() => setToast(null), message ? 5200 : 3600);
  }, []);

  const confirm = useCallback((options: ConfirmOptions) => new Promise<boolean>((resolve) => {
    setDialog({ ...options, resolve });
  }), []);

  const inform = useCallback(({ title, message, tone = 'info', buttonLabel = 'Entendido' }: { title: string; message?: string; tone?: Tone; buttonLabel?: string }) =>
    new Promise<void>((resolve) => {
      setDialog({ title, message, confirmLabel: buttonLabel, icon: toneStyle[tone].icon, alertOnly: true, resolve: () => resolve() });
    }), []);

  const choose = useCallback(<T extends string>(options: ChooseOptions<T>) => new Promise<T | null>((resolve) => {
    setChoice({ ...options, resolve: resolve as (value: string | null) => void });
  }), []);

  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  function close(result: boolean) {
    dialog?.resolve(result);
    setDialog(null);
    choice?.resolve(null);
    setChoice(null);
  }

  function pick(value: string) {
    choice?.resolve(value);
    setChoice(null);
  }

  const value = useMemo(() => ({ notify, confirm, inform, choose }), [notify, confirm, inform, choose]);

  return (
    <FeedbackContext.Provider value={value}>
      {children}
      {toast && <ToastView key={toast.id} toast={toast} onClose={() => setToast(null)} />}
      <Modal visible={Boolean(dialog || choice)} transparent animationType="fade" onRequestClose={() => close(false)} statusBarTranslucent>
        <Pressable style={styles.overlay} onPress={() => close(false)} accessibilityLabel="Cerrar">
          {dialog && (
            <Pressable style={styles.dialog} onPress={() => {}} accessibilityViewIsModal accessibilityRole="alert">
              <View style={[styles.dialogIcon, { backgroundColor: dialog.destructive ? theme.colors.dangerSoft : theme.colors.primarySoft }]}>
                <Ionicons
                  name={dialog.icon ?? (dialog.destructive ? 'warning-outline' : 'help-circle-outline')}
                  size={26}
                  color={dialog.destructive ? theme.colors.danger : theme.colors.secondary}
                />
              </View>
              <Text style={styles.dialogTitle}>{dialog.title}</Text>
              {!!dialog.message && <Text style={styles.dialogMessage}>{dialog.message}</Text>}
              <View style={styles.dialogActions}>
                <AppButton title={dialog.confirmLabel} variant={dialog.destructive ? 'danger' : 'primary'} onPress={() => close(true)} />
                {!dialog.alertOnly && <AppButton title={dialog.cancelLabel ?? 'Cancelar'} variant="quiet" onPress={() => close(false)} />}
              </View>
            </Pressable>
          )}
          {choice && !dialog && (
            <Pressable style={styles.dialog} onPress={() => {}} accessibilityViewIsModal>
              {choice.label ? (
                <Text style={styles.choiceHeading}>{choice.label}</Text>
              ) : (
                <View style={[styles.dialogIcon, { backgroundColor: theme.colors.primarySoft }]}>
                  <Ionicons name={choice.icon ?? 'help-circle-outline'} size={26} color={theme.colors.secondary} />
                </View>
              )}
              <Text style={styles.dialogTitle}>{choice.title}</Text>
              {!!choice.message && <Text style={styles.dialogMessage}>{choice.message}</Text>}
              <View style={styles.choices}>
                {choice.options.map((option) => (
                  <Pressable
                    key={option.value}
                    accessibilityRole="button"
                    accessibilityLabel={option.description ? `${option.label}. ${option.description}` : option.label}
                    onPress={() => pick(option.value)}
                    style={({ pressed }) => [styles.choice, pressed && styles.choicePressed]}
                  >
                    {option.tag ? (
                      <View style={styles.choiceTag}><Text style={styles.choiceTagText}>{option.tag}</Text></View>
                    ) : option.icon && <Ionicons name={option.icon} size={22} color={theme.colors.secondary} />}
                    <View style={styles.choiceCopy}>
                      <Text style={styles.choiceLabel}>{option.label}</Text>
                      {!!option.description && <Text style={styles.choiceDescription}>{option.description}</Text>}
                    </View>
                    <Ionicons name="chevron-forward" size={18} color={theme.colors.textMuted} />
                  </Pressable>
                ))}
              </View>
              <View style={[styles.dialogActions, styles.choiceActions]}>
                <AppButton title={choice.cancelLabel ?? 'Cancelar'} variant="quiet" onPress={() => close(false)} />
              </View>
            </Pressable>
          )}
        </Pressable>
      </Modal>
    </FeedbackContext.Provider>
  );
}

function ToastView({ toast, onClose }: { toast: Toast; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const enter = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.spring(enter, { toValue: 1, useNativeDriver: true, friction: 8, tension: 70 }).start();
  }, [enter]);
  const tone = toneStyle[toast.tone];
  return (
    <Animated.View
      pointerEvents="box-none"
      style={[styles.toastWrap, { top: insets.top + 10, opacity: enter, transform: [{ translateY: enter.interpolate({ inputRange: [0, 1], outputRange: [-24, 0] }) }] }]}
    >
      <Pressable onPress={onClose} accessibilityRole="alert" accessibilityHint="Toca para cerrar" style={[styles.toast, { borderColor: tone.color }]}>
        <Ionicons name={tone.icon} size={22} color={tone.color} />
        <View style={styles.toastCopy}>
          <Text style={styles.toastTitle}>{toast.title}</Text>
          {!!toast.message && <Text style={styles.toastMessage}>{toast.message}</Text>}
        </View>
      </Pressable>
    </Animated.View>
  );
}

export function useFeedback() {
  const context = useContext(FeedbackContext);
  if (!context) throw new Error('useFeedback debe usarse dentro de FeedbackProvider.');
  return context;
}

const styles = StyleSheet.create({
  toastWrap: { position: 'absolute', left: 14, right: 14, alignItems: 'center', zIndex: 50 },
  toast: {
    width: '100%',
    maxWidth: 520,
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 12,
    padding: 15,
    borderRadius: theme.radius.medium,
    borderWidth: 1,
    borderLeftWidth: 4,
    backgroundColor: theme.colors.surfaceRaised,
    ...theme.shadow.card,
  },
  toastCopy: { flex: 1 },
  toastTitle: { color: theme.colors.text, fontSize: 15, fontWeight: '700', lineHeight: 21 },
  toastMessage: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 3 },
  overlay: { flex: 1, backgroundColor: theme.colors.overlay, alignItems: 'center', justifyContent: 'center', padding: 22 },
  dialog: {
    width: '100%',
    maxWidth: 420,
    padding: 24,
    borderRadius: theme.radius.large,
    backgroundColor: theme.colors.surfaceRaised,
    borderWidth: 1,
    borderColor: theme.colors.border,
    ...theme.shadow.card,
  },
  dialogIcon: { width: 52, height: 52, borderRadius: 18, alignItems: 'center', justifyContent: 'center', marginBottom: 16 },
  dialogTitle: { color: theme.colors.text, ...theme.type.title },
  dialogMessage: { color: theme.colors.textSecondary, ...theme.type.body, marginTop: 8 },
  dialogActions: { gap: 8, marginTop: 22 },
  choices: { gap: 10, marginTop: 18 },
  choiceActions: { marginTop: 12 },
  choiceHeading: { color: theme.colors.secondary, fontSize: 13, fontWeight: '700', marginBottom: 6 },
  choiceTag: {
    width: 58,
    paddingVertical: 5,
    borderRadius: 8,
    backgroundColor: theme.colors.primarySoft,
    alignItems: 'center',
  },
  choiceTagText: { color: theme.colors.secondary, fontSize: 13, fontWeight: '800' },
  choice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingVertical: 12,
    paddingHorizontal: 14,
    minHeight: 56,
    borderRadius: theme.radius.medium,
    borderWidth: 1,
    borderColor: theme.colors.border,
    backgroundColor: theme.colors.surface,
  },
  choicePressed: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primarySoft },
  choiceCopy: { flex: 1 },
  choiceLabel: { color: theme.colors.text, fontSize: 15, fontWeight: '700' },
  choiceDescription: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 18, marginTop: 2 },
});
