// Paleta Aegis: violeta sobre un fondo nocturno.
const colors = {
  background: '#0B0614',
  surface: '#140C22',
  surfaceRaised: '#1C1130',
  surfaceSoft: '#241640',
  border: '#2E1F4A',
  borderStrong: '#45306B',

  primary: '#7B2CFF',
  primaryPressed: '#6A1FEB',
  secondary: '#C07BFF',
  darkAccent: '#4A148C',
  primarySoft: 'rgba(123, 44, 255, 0.16)',
  primaryDark: '#4A148C',

  text: '#E6E2EC',
  textSecondary: '#A9A3B3',
  textMuted: '#7D7689',
  onPrimary: '#FFFFFF',
  white: '#FFFFFF',

  accent: '#C07BFF',
  accentSoft: 'rgba(192, 123, 255, 0.14)',
  success: '#5FD8A4',
  successSoft: 'rgba(95, 216, 164, 0.13)',
  warning: '#F4BE62',
  warningSoft: 'rgba(244, 190, 98, 0.13)',
  danger: '#FF7A93',
  dangerSoft: 'rgba(255, 122, 147, 0.13)',
  overlay: 'rgba(5, 2, 10, 0.72)',
};

export const theme = {
  colors,
  radius: { small: 12, medium: 16, large: 24, pill: 999 },
  spacing: { xs: 6, sm: 10, md: 16, lg: 22, xl: 30, xxl: 40 },
  type: {
    display: { fontSize: 30, lineHeight: 36, fontWeight: '800' as const, letterSpacing: -0.6 },
    title: { fontSize: 22, lineHeight: 28, fontWeight: '700' as const, letterSpacing: -0.3 },
    heading: { fontSize: 17, lineHeight: 23, fontWeight: '700' as const },
    body: { fontSize: 15, lineHeight: 22 },
    small: { fontSize: 13, lineHeight: 19 },
    tiny: { fontSize: 12, lineHeight: 17 },
  },
  shadow: {
    card: {
      shadowColor: '#000000',
      shadowOffset: { width: 0, height: 8 },
      shadowOpacity: 0.28,
      shadowRadius: 18,
      elevation: 3,
    },
    glow: {
      shadowColor: '#7B2CFF',
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.45,
      shadowRadius: 18,
      elevation: 6,
    },
  },
} as const;
