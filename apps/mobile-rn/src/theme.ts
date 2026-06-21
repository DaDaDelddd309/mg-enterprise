/**
 * 主题 - 跟 PWA 保持一致 (#3498DB 蓝)
 */
export const Colors = {
  primary: '#3498DB',
  primaryDark: '#2980B9',
  bg: '#1a1a1a',
  bgElevated: '#2a2a2a',
  bgInput: '#2a2a2a',
  text: '#ffffff',
  textMuted: '#999999',
  textSubtle: '#666666',
  border: '#444444',
  success: '#2ECC71',
  warning: '#F39C12',
  danger: '#E74C3C',
  recording: '#E74C3C',
};

export const Spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
};

export const Radius = {
  sm: 4,
  md: 8,
  lg: 12,
  xl: 16,
  pill: 999,
};

export const Typography = {
  h1: {fontSize: 28, fontWeight: '700' as const},
  h2: {fontSize: 22, fontWeight: '600' as const},
  h3: {fontSize: 18, fontWeight: '600' as const},
  body: {fontSize: 15, fontWeight: '400' as const},
  caption: {fontSize: 13, fontWeight: '400' as const},
  mono: {fontSize: 14, fontFamily: 'monospace' as const},
};
