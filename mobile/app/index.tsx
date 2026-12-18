import { Redirect } from 'expo-router';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { BrandMark } from '@/components/Brand';
import { useSession } from '@/services/session';
import { theme } from '@/theme';

export default function IndexRoute() {
  const { ready, user } = useSession();
  if (!ready) {
    return (
      <View style={styles.container}>
        <BrandMark size={96} glow />
        <ActivityIndicator style={styles.spinner} color={theme.colors.secondary} />
      </View>
    );
  }
  return <Redirect href={user ? '/(tabs)' : '/welcome'} />;
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: theme.colors.background },
  spinner: { marginTop: 28 },
});
