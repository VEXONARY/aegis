import { useState } from 'react';
import {
  Button,
  PermissionsAndroid,
  Platform,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from 'react-native';
import { StatusBar } from 'expo-status-bar';

import { dump, DumpResult, version } from './modules/aegis-pgdump';

async function pedirPermisoNotificaciones() {
  if (Platform.OS === 'android' && Number(Platform.Version) >= 33) {
    await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
  }
}

function describir(r: DumpResult) {
  if (!r.ok) return `Error: ${r.error ?? 'desconocido'}`;
  const mb = (r.bytes / (1024 * 1024)).toFixed(2);
  return `Copia correcta\n${mb} MB en ${r.seconds.toFixed(1)} s\n${r.path}`;
}

export default function App() {
  const [host, setHost] = useState('');
  const [port, setPort] = useState('5432');
  const [database, setDatabase] = useState('');
  const [user, setUser] = useState('');
  const [password, setPassword] = useState('');
  const [ssl, setSsl] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [resultado, setResultado] = useState('');

  async function verVersion() {
    setOcupado(true);
    try {
      setResultado(await version());
    } catch (e) {
      setResultado(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setOcupado(false);
    }
  }

  async function copiar() {
    setOcupado(true);
    setResultado('Copiando…');
    try {
      await pedirPermisoNotificaciones();
      const fileName = `${database || 'base'}-${Date.now()}.dump`;
      const r = await dump(
        {
          host: host.trim(),
          port: Number(port) || 5432,
          database: database.trim(),
          user: user.trim(),
          password,
          sslmode: ssl ? 'require' : 'disable',
        },
        fileName,
      );
      setResultado(describir(r));
    } catch (e) {
      setResultado(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <Text style={styles.title}>pg_dump en Android</Text>
      <TextInput style={styles.input} placeholder="Host" value={host} onChangeText={setHost}
        autoCapitalize="none" autoCorrect={false} />
      <TextInput style={styles.input} placeholder="Puerto" value={port} onChangeText={setPort}
        keyboardType="number-pad" />
      <TextInput style={styles.input} placeholder="Base de datos" value={database}
        onChangeText={setDatabase} autoCapitalize="none" autoCorrect={false} />
      <TextInput style={styles.input} placeholder="Usuario" value={user} onChangeText={setUser}
        autoCapitalize="none" autoCorrect={false} />
      <TextInput style={styles.input} placeholder="Contraseña" value={password}
        onChangeText={setPassword} secureTextEntry autoCapitalize="none" autoCorrect={false} />
      <View style={styles.row}>
        <Text>SSL (require)</Text>
        <Switch value={ssl} onValueChange={setSsl} />
      </View>
      <View style={styles.row}>
        <Button title="Versión" onPress={verVersion} disabled={ocupado} />
        <Button title="Copiar" onPress={copiar} disabled={ocupado} />
      </View>
      <Text selectable style={styles.result}>{resultado}</Text>
      <StatusBar style="auto" />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 20, paddingTop: 60, gap: 10 },
  title: { fontSize: 20, fontWeight: '600', marginBottom: 8 },
  input: { borderWidth: 1, borderColor: '#bbb', borderRadius: 6, padding: 10 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  result: { marginTop: 12, fontFamily: Platform.OS === 'android' ? 'monospace' : undefined },
});
