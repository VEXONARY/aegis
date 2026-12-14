import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import AppButton from '@/components/AppButton';
import { useFeedback } from '@/components/Feedback';
import Field from '@/components/Field';
import FormSection from '@/components/FormSection';
import Notice from '@/components/Notice';
import SwitchRow from '@/components/SwitchRow';
import { friendlyError } from '@/services/messages';
import { AvailableSupabaseProject, fetchSupabaseProjects, importSupabaseProjects } from '@/services/projects';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

const POOLER_OPTIONS = [
  { value: 'session' as const, title: 'Estándar', detail: 'Recomendada para copias de seguridad.' },
  { value: 'transaction' as const, title: 'Conexiones cortas', detail: 'Úsala solo si Supabase te lo indica.' },
];

export default function ImportSupabaseScreen() {
  const { ready, user, request } = useSession();
  const { notify, inform } = useFeedback();
  const [token, setToken] = useState('');
  const [accountName, setAccountName] = useState('');
  const [available, setAvailable] = useState<AvailableSupabaseProject[] | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [existingCount, setExistingCount] = useState(0);
  const [dbPassword, setDbPassword] = useState('');
  const [poolerMode, setPoolerMode] = useState<'session' | 'transaction'>('session');
  const [testFirst, setTestFirst] = useState(true);
  const [searching, setSearching] = useState(false);
  const [importing, setImporting] = useState(false);
  const [searchError, setSearchError] = useState('');

  if (!ready) return <View style={styles.loader}><ActivityIndicator color={theme.colors.secondary} /></View>;
  if (user?.rol !== 'admin') return <Redirect href="/(tabs)" />;

  const chosen = Object.keys(selected).filter((ref) => selected[ref]);
  const allSelected = Boolean(available?.length) && chosen.length === available?.length;

  async function search() {
    if (!token.trim()) return;
    setSearching(true);
    setSearchError('');
    setAvailable(null);
    setSelected({});
    try {
      const result = await fetchSupabaseProjects(request, token.trim());
      setAvailable(result.available);
      setExistingCount(result.existing_count);
      if (result.available.length === 1) setSelected({ [result.available[0].ref]: true });
    } catch (error) {
      setSearchError(friendlyError(error, 'Revisa que el token esté completo y siga vigente.'));
    } finally {
      setSearching(false);
    }
  }

  function toggleAll() {
    if (!available) return;
    setSelected(allSelected ? {} : Object.fromEntries(available.map((project) => [project.ref, true])));
  }

  async function submit() {
    if (!chosen.length) return;
    setImporting(true);
    try {
      const result = await importSupabaseProjects(request, {
        pat: token.trim(),
        account_name: accountName.trim() || 'Mi cuenta de Supabase',
        selected_projects: chosen,
        db_password: dbPassword,
        pooler_mode: poolerMode,
        test_connection: testFirst,
      });
      if (result.created && !result.errors.length) {
        notify('success', result.created === 1 ? 'Proyecto agregado' : `${result.created} proyectos agregados`, 'Ya aparecen en tu lista de bases.');
        router.replace('/(tabs)');
        return;
      }
      await inform({
        tone: result.created ? 'warning' : 'danger',
        title: result.created ? `Agregamos ${result.created} de ${chosen.length} proyectos` : 'No pudimos agregar los proyectos',
        message: [
          result.errors.length ? 'Estos tuvieron problemas:' : '',
          ...result.errors.map((line) => `• ${line}`),
          result.created ? '' : 'Revisa la contraseña de la base o desactiva la prueba de conexión e inténtalo de nuevo.',
        ].filter(Boolean).join('\n'),
      });
      if (result.created) router.replace('/(tabs)');
    } catch (error) {
      notify('danger', 'No pudimos traer los proyectos', friendlyError(error));
    } finally {
      setImporting(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe} edges={['bottom', 'left', 'right']}>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
          <View style={styles.column}>
            <Text style={styles.intro}>Trae tus proyectos de Supabase para que Aegis haga sus copias de seguridad.</Text>

            <FormSection step={1} title="Conecta tu cuenta" subtitle="Aegis usa un token de acceso para ver tus proyectos. No se guarda en este dispositivo.">
              <Field
                label="Token de acceso"
                icon="key-outline"
                value={token}
                onChangeText={(text) => { setToken(text.trim()); setAvailable(null); setSearchError(''); }}
                placeholder="sbp_…"
                secure
                error={searchError || undefined}
                hint="En supabase.com abre tu perfil, entra a «Access Tokens» y pulsa «Generate new token»."
                returnKeyType="search"
                onSubmitEditing={() => void search()}
              />
              <Field label="¿Cómo quieres llamar a esta cuenta?" icon="pricetag-outline" value={accountName} onChangeText={setAccountName} placeholder="Mi cuenta de Supabase" autoCapitalize="sentences" optional />
              <View style={styles.sectionAction}>
                <AppButton title="Buscar mis proyectos" loadingTitle="Buscando…" icon="search" variant={available ? 'secondary' : 'primary'} loading={searching} disabled={!token.trim()} onPress={() => void search()} />
              </View>
            </FormSection>

            {available && (
              <FormSection step={2} title="Elige los proyectos" subtitle={existingCount ? `${existingCount === 1 ? 'Un proyecto ya estaba' : `${existingCount} proyectos ya estaban`} en Aegis y no aparece${existingCount === 1 ? '' : 'n'} aquí.` : undefined}>
                {!available.length ? (
                  <View style={styles.sectionAction}>
                    <Notice
                      tone="info"
                      title={existingCount ? 'Ya tienes todos tus proyectos' : 'No encontramos proyectos'}
                      message={existingCount ? 'Todos los proyectos de esta cuenta ya están en Aegis.' : 'Esta cuenta de Supabase no tiene proyectos a los que el token pueda acceder.'}
                    />
                  </View>
                ) : (
                  <>
                    {available.length > 1 && (
                      <Pressable onPress={toggleAll} accessibilityRole="button" style={styles.selectAll}>
                        <Text style={styles.selectAllText}>{allSelected ? 'Quitar todos' : 'Elegir todos'}</Text>
                      </Pressable>
                    )}
                    <View style={styles.projects}>
                      {available.map((project) => {
                        const checked = Boolean(selected[project.ref]);
                        return (
                          <Pressable
                            key={project.ref}
                            onPress={() => setSelected((current) => ({ ...current, [project.ref]: !current[project.ref] }))}
                            style={({ pressed }) => [styles.projectRow, checked && styles.projectChecked, pressed && styles.pressed]}
                            accessibilityRole="checkbox"
                            accessibilityState={{ checked }}
                          >
                            <View style={[styles.checkbox, checked && styles.checkboxOn]}>{checked && <Ionicons name="checkmark" size={15} color={theme.colors.white} />}</View>
                            <Text style={styles.projectName} numberOfLines={2}>{project.name}</Text>
                          </Pressable>
                        );
                      })}
                    </View>
                  </>
                )}
              </FormSection>
            )}

            {!!available?.length && (
              <FormSection step={3} title="Acceso a la base" subtitle="Solo si Supabase te pide la contraseña de la base de datos.">
                <Field label="Contraseña de la base" icon="lock-closed-outline" value={dbPassword} onChangeText={setDbPassword} placeholder="La que creaste al hacer el proyecto" secure optional />
                <Text style={styles.label}>Tipo de conexión</Text>
                <View style={styles.pooler} accessibilityRole="radiogroup">
                  {POOLER_OPTIONS.map((option) => {
                    const active = poolerMode === option.value;
                    return (
                      <Pressable key={option.value} onPress={() => setPoolerMode(option.value)} accessibilityRole="radio" accessibilityState={{ selected: active }} style={[styles.poolerOption, active && styles.poolerActive]}>
                        <Text style={[styles.poolerTitle, active && styles.poolerTitleActive]}>{option.title}</Text>
                        <Text style={styles.poolerDetail}>{option.detail}</Text>
                      </Pressable>
                    );
                  })}
                </View>
                <SwitchRow label="Probar antes de agregar" detail="Comprobamos que Aegis puede entrar a cada base." value={testFirst} onChange={setTestFirst} />
                <View style={styles.gap} />
              </FormSection>
            )}

            {!!available?.length && (
              <AppButton
                title={chosen.length ? `Agregar ${chosen.length === 1 ? '1 proyecto' : `${chosen.length} proyectos`}` : 'Elige al menos un proyecto'}
                loadingTitle={testFirst ? 'Probando y agregando…' : 'Agregando…'}
                icon="add-circle-outline"
                loading={importing}
                disabled={!chosen.length}
                onPress={() => void submit()}
              />
            )}
            <Text style={styles.footer}>¿Tu base no está en Supabase? Puedes conectarla directamente desde «Agregar».</Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  loader: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  flex: { flex: 1 },
  content: { padding: 20, paddingTop: 8, paddingBottom: 40 },
  column: { width: '100%', maxWidth: 640, alignSelf: 'center' },
  intro: { color: theme.colors.textSecondary, ...theme.type.body, marginBottom: 18 },
  sectionAction: { marginBottom: 16 },
  selectAll: { alignSelf: 'flex-end', minHeight: 36, justifyContent: 'center', marginTop: -6 },
  selectAllText: { color: theme.colors.secondary, fontSize: 14, fontWeight: '600' },
  projects: { gap: 8, marginBottom: 16 },
  projectRow: { minHeight: 54, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 14, borderRadius: theme.radius.medium, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.background },
  projectChecked: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primarySoft },
  pressed: { opacity: 0.8 },
  checkbox: { width: 22, height: 22, borderRadius: 7, borderWidth: 2, borderColor: theme.colors.textMuted, alignItems: 'center', justifyContent: 'center' },
  checkboxOn: { backgroundColor: theme.colors.primary, borderColor: theme.colors.primary },
  projectName: { flex: 1, color: theme.colors.text, fontSize: 15, fontWeight: '600' },
  label: { color: theme.colors.text, fontSize: 14, fontWeight: '600', marginBottom: 8 },
  pooler: { flexDirection: 'row', gap: 8, marginBottom: 6 },
  poolerOption: { flex: 1, padding: 12, borderRadius: theme.radius.medium, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.background },
  poolerActive: { borderColor: theme.colors.primary, backgroundColor: theme.colors.primarySoft },
  poolerTitle: { color: theme.colors.text, fontSize: 14, fontWeight: '600' },
  poolerTitleActive: { color: theme.colors.white },
  poolerDetail: { color: theme.colors.textSecondary, fontSize: 12, lineHeight: 16, marginTop: 3 },
  gap: { height: 8 },
  footer: { color: theme.colors.textMuted, fontSize: 13, lineHeight: 19, textAlign: 'center', marginTop: 22 },
});
