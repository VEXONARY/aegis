const colors = {
  background: '#F4F7F8',
  surface: '#FFFFFF',
  surfaceSoft: '#EAF4F3',
  surfaceRaised: '#F8FBFB',
  primary: '#11766F',
  primaryDark: '#0C5E58',
  primarySoft: '#DDF0ED',
  accent: '#D98A3A',
  accentSoft: '#FFF2E3',
  text: '#172B3A',
  textSecondary: '#5B6D79',
  textMuted: '#81909A',
  border: '#DCE6E8',
  success: '#18845E',
  successSoft: '#E5F5EE',
  warning: '#A86012',
  warningSoft: '#FFF2DD',
  danger: '#B42318',
  dangerSoft: '#FDECEA',
  white: '#FFFFFF',
};

export const theme = {
  colors,
  radius: { small: 12, medium: 18, large: 26, pill: 999 },
  spacing: { xs: 6, sm: 10, md: 16, lg: 22, xl: 30, xxl: 40 },
  shadow: {
    card: {
      shadowColor: '#173B46',
      shadowOffset: { width: 0, height: 3 },
      shadowOpacity: 0.055,
      shadowRadius: 12,
      elevation: 2,
    },
  },
} as const;
