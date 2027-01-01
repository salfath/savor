import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'id.web.gcg.savor',
  appName: 'Savor',
  webDir: 'www',
  server: {
    url: 'https://savor.gcg.web.id/kerja',
    cleartext: false,
    androidScheme: 'https',
  },
};

export default config;
