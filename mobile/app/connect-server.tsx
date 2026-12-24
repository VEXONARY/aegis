import { CameraView, useCameraPermissions } from 'expo-camera';
import { router } from 'expo-router';
import { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';

import AppButton from '@/components/AppButton';
import AuthSheet from '@/components/AuthSheet';
import Field from '@/components/Field';
import Notice from '@/components/Notice';
import { ConnectedServer, getDevelopmentApiBaseUrl, verifyServer } from '@/services/api';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function ConnectServerScreen() {
  const { server, connectToServer } = useSession();
  const [url, setUrl] = useState(() => getDevelopmentApiBaseUrl() ?? '');
  const [candidate, setCandidate] = useState<ConnectedServer | null>(null);
  const [scanning, setScanning] = useState(false);
  const [scanned, setScanned] = useState(false);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [permission, requestPermission] = useCameraPermissions();

  async function checkServer() {
    setChecking(true);
    setError('');
    setCandidate(null);
    try {
      setCandidate(await verifyServer(url));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No pudimos comprobar el servidor.');
    } finally {
      setChecking(false);
    }
  }

  async function startScanner() {
    if (Platform.OS === 'web') {
      setError('El escaneo QR está disponible en Android y iOS. Escribe la URL en el navegador.');
      return;
    }
    if (!permission?.granted) {
      const result = await requestPermission();
      if (!result.granted) {
        setError('Necesitamos permiso de cámara para leer el QR del servidor.');
        return;
      }
    }
    setScanned(false);
    setScanning(true);
    setError('');
  }

  async function useServer() {
    if (!candidate || saving) return;
    setSaving(true);
    try {
      await connectToServer(candidate);
      router.replace('/login');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No pudimos activar este servidor.');
    } finally {
      setSaving(false);
    }
  }

  const domain = candidate ? new URL(candidate.apiBaseUrl).host : '';

  return (
    <AuthSheet back backdropBack compact title="Conecta tu servidor" subtitle="La dirección de esta instancia quedará guardada en este dispositivo.">
      <Field
        label="URL de Aegis"
        icon="link-outline"
        value={url}
        onChangeText={(value) => { setUrl(value); setCandidate(null); setError(''); }}
        placeholder="https://aegis.ejemplo.com/api"
        keyboardType="url"
        autoCapitalize="none"
        autoComplete="url"
        hint="Puedes pegar la dirección de la API o escanear un QR local."
      />
      {scanning && (
        <View style={styles.scanner}>
          <CameraView
            style={styles.camera}
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={scanned ? undefined : ({ data }) => {
              setScanned(true);
              setScanning(false);
              setUrl(data.trim());
              setCandidate(null);
              setError('');
            }}
          />
          <AppButton title="Cerrar cámara" variant="quiet" onPress={() => setScanning(false)} />
        </View>
      )}
      {!scanning && Platform.OS !== 'web' && (
        <Pressable accessibilityRole="button" onPress={() => void startScanner()} style={styles.scanLink}>
          <Text style={styles.scanText}>Escanear QR del servidor</Text>
        </Pressable>
      )}
      {!!error && <View style={styles.notice}><Notice tone="danger" icon="alert-circle-outline" title="No pudimos conectar" message={error} /></View>}
      {candidate && (
        <View style={styles.notice}>
          <Notice
            tone="success"
            icon="shield-checkmark-outline"
            title="Servidor compatible"
            message={`Confirma que quieres usar ${domain}. API ${candidate.apiVersion}. ID de instancia ${candidate.instanceId.slice(-8)}.`}
          />
          {server && (server.instanceId !== candidate.instanceId || server.apiBaseUrl !== candidate.apiBaseUrl) && (
            <Text style={styles.switchNote}>Al continuar se cerrará la sesión anterior. Sus credenciales locales seguirán separadas por servidor y cuenta.</Text>
          )}
          <View style={styles.confirmButton}>
            <AppButton title="Usar este servidor" icon="arrow-forward" loading={saving} onPress={() => void useServer()} />
          </View>
        </View>
      )}
      {!candidate && <AppButton title="Verificar servidor" icon="search-outline" loading={checking} disabled={!url.trim()} onPress={() => void checkServer()} />}
      <View style={styles.cancel}>
        <AppButton title="Volver" variant="quiet" onPress={() => router.back()} />
      </View>
    </AuthSheet>
  );
}

const styles = StyleSheet.create({
  scanner: { overflow: 'hidden', borderRadius: theme.radius.medium, marginBottom: 14 },
  camera: { width: '100%', height: 240 },
  scanLink: { minHeight: 42, alignItems: 'center', justifyContent: 'center', marginTop: -8, marginBottom: 10 },
  scanText: { color: theme.colors.secondary, fontWeight: '700', fontSize: 14 },
  notice: { marginBottom: 14 },
  switchNote: { color: theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 10 },
  confirmButton: { marginTop: 14 },
  cancel: { marginTop: 4 },
});
