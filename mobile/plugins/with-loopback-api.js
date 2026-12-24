const fs = require('node:fs/promises');
const path = require('node:path');
const { withAndroidManifest, withDangerousMod } = require('@expo/config-plugins');

function makeNetworkSecurityConfig() {
  const hosts = new Set(['localhost', '127.0.0.1']);
  const apiUrl = process.env.NODE_ENV === 'development' ? process.env.EXPO_PUBLIC_API_URL : undefined;
  if (apiUrl) {
    try {
      const parsed = new URL(apiUrl);
      if (parsed.protocol === 'http:') hosts.add(parsed.hostname);
    } catch {
      // La validación de URL corresponde al cliente de API en tiempo de ejecución.
    }
  }
  const domains = [...hosts]
    .map((host) => `    <domain includeSubdomains="false">${host}</domain>`)
    .join('\n');
  return `<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
  <base-config cleartextTrafficPermitted="false" />
  <domain-config cleartextTrafficPermitted="true">
${domains}
  </domain-config>
</network-security-config>
`;
}

module.exports = function withLoopbackApi(config) {
  config = withAndroidManifest(config, (modConfig) => {
    const application = modConfig.modResults.manifest.application?.[0];
    if (!application) throw new Error('No se encontró la aplicación Android en AndroidManifest.xml.');
    application.$['android:networkSecurityConfig'] = '@xml/network_security_config';
    return modConfig;
  });

  return withDangerousMod(config, [
    'android',
    async (modConfig) => {
      const xmlDir = path.join(modConfig.modRequest.platformProjectRoot, 'app', 'src', 'main', 'res', 'xml');
      await fs.mkdir(xmlDir, { recursive: true });
      await fs.writeFile(path.join(xmlDir, 'network_security_config.xml'), makeNetworkSecurityConfig(), 'utf8');
      return modConfig;
    },
  ]);
};
