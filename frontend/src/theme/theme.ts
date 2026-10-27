import {
  createTheme,
  defaultVariantColorsResolver,
  parseThemeColor,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  type VariantColorsResolver,
} from '@mantine/core';
import { tokens } from './tokens';

const c = tokens.color;

// Палитры по 10 оттенков: индекс 6 — значение токена, 8 — «сильный» оттенок.
const tour: MantineColorsTuple = [
  '#FFF2EC', '#FFE2D5', '#FFC3A8', '#FFA27A', '#FF8655', '#FE7140', c.primary, '#E54E1A', c.primaryStrong, '#9E320B',
];
const amber: MantineColorsTuple = [
  '#FFF8E6', '#FFEFC2', '#FFE08A', '#FFD152', '#FDC12B', '#FBB212', c.amber, '#DB8E00', '#B57500', '#8A5900',
];
const sun: MantineColorsTuple = [
  '#FEFBE8', '#FCF5C9', '#FAEE9F', '#F8E77F', '#F7E26F', '#F6DF66', c.sun, '#D9C14A', '#A8942F', '#7A6B1D',
];
const ink: MantineColorsTuple = [
  '#F7F1EA', '#E9DDD0', '#D2BEAA', '#B89C83', '#9C7D63', '#836650', c.inkMuted, '#54412F', '#3F2E20', c.ink,
];
const green: MantineColorsTuple = [
  '#EAF6EF', '#D3EBDD', '#A8D6BC', '#7BC199', '#55AE7B', '#3E9866', c.success, '#276A42', '#1F5735', '#164228',
];
const red: MantineColorsTuple = [
  '#FCEDEC', '#F8D6D4', '#EFAAA6', '#E57D77', '#DB5850', '#C93C33', c.danger, '#981F19', '#7D1914', '#5F120F',
];

// Правило контраста 05-design.md: на #FE5D26 — тёмный текст; при наведении фон #C8400F и белый текст;
// текст акцентного цвета (light/outline/subtle) — #C8400F.
const variantColorResolver: VariantColorsResolver = (input) => {
  const defaults = defaultVariantColorsResolver(input);
  const parsed = parseThemeColor({ color: input.color || input.theme.primaryColor, theme: input.theme });

  if (parsed.isThemeColor && parsed.color === 'tour') {
    if (input.variant === 'filled') {
      return { background: c.primary, hover: c.primaryStrong, color: c.ink, hoverColor: '#FFFFFF', border: 'transparent' };
    }
    if (input.variant === 'light') {
      return { ...defaults, background: 'rgba(254, 93, 38, 0.12)', hover: 'rgba(254, 93, 38, 0.2)', color: c.primaryStrong };
    }
    if (input.variant === 'outline') {
      return { ...defaults, color: c.primaryStrong, border: `1px solid ${c.primaryStrong}` };
    }
    if (input.variant === 'subtle') {
      return { ...defaults, color: c.primaryStrong };
    }
  }
  if (parsed.isThemeColor && (parsed.color === 'amber' || parsed.color === 'sun') && input.variant === 'filled') {
    const bg = parsed.color === 'amber' ? c.amber : c.sun;
    return { background: bg, hover: bg, color: c.ink, border: 'transparent' };
  }
  if (parsed.isThemeColor && parsed.color === 'amber' && input.variant === 'light') {
    return { ...defaults, background: 'rgba(250, 163, 0, 0.18)', color: '#7A4E00' };
  }
  return defaults;
};

export const theme = createTheme({
  primaryColor: 'tour',
  primaryShade: 6,
  colors: { tour, amber, sun, ink, green, red },
  black: c.ink,
  fontFamily: tokens.font.body,
  headings: {
    fontFamily: tokens.font.heading,
    fontWeight: '600',
    sizes: {
      h1: { fontSize: '2rem', lineHeight: '1.25' },
      h2: { fontSize: '1.5rem', lineHeight: '1.3' },
      h3: { fontSize: '1.2rem', lineHeight: '1.35' },
      h4: { fontSize: '1.05rem', lineHeight: '1.4' },
    },
  },
  fontSizes: { md: '1rem' },
  lineHeights: { md: '1.5' },
  defaultRadius: 'md',
  radius: { xs: '6px', sm: '8px', md: `${tokens.radius.control}px`, lg: `${tokens.radius.card}px`, xl: '20px' },
  spacing: { xs: '8px', sm: '12px', md: '16px', lg: '24px', xl: '32px' },
  shadows: { sm: '0 2px 10px rgba(46, 31, 20, .06)', md: tokens.shadow.card, lg: '0 10px 32px rgba(46, 31, 20, .12)' },
  variantColorResolver,
  // Тёмный текст на светлых заливках (оранжевый, янтарный): контраст по 05-design.md.
  autoContrast: true,
  luminanceThreshold: 0.25,
  cursorType: 'pointer',
  components: {
    Card: { defaultProps: { radius: 'lg', withBorder: true, shadow: 'md', padding: 'lg' } },
    Paper: { defaultProps: { radius: 'lg' } },
    Badge: { defaultProps: { radius: 'xl' } },
    // Подпись кнопки «показать пароль» для экранных дикторов — на русском (по умолчанию в Mantine английская).
    PasswordInput: { defaultProps: { visibilityToggleButtonProps: { 'aria-label': 'Показать или скрыть пароль' } } },
    Button: { defaultProps: { radius: 'md' } },
  },
});

export const cssVariablesResolver: CSSVariablesResolver = () => ({
  variables: {
    '--c-primary': c.primary,
    '--c-primary-strong': c.primaryStrong,
    '--c-amber': c.amber,
    '--c-cream': c.cream,
    '--c-sun': c.sun,
    '--c-surface': c.surface,
    '--c-ink': c.ink,
    '--c-ink-muted': c.inkMuted,
    '--c-border': c.border,
    '--c-success': c.success,
    '--c-danger': c.danger,
    '--shadow-card': tokens.shadow.card,
    '--font-heading': tokens.font.heading,
  },
  light: {
    '--mantine-color-body': c.cream,
    '--mantine-color-text': c.ink,
    '--mantine-color-dimmed': c.inkMuted,
    '--mantine-color-anchor': c.primaryStrong,
    '--mantine-color-default': c.surface,
    '--mantine-color-default-hover': '#FFF4DE',
    '--mantine-color-default-color': c.ink,
    '--mantine-color-default-border': c.border,
    '--mantine-color-error': c.danger,
    '--mantine-color-success': c.success,
    '--mantine-color-placeholder': '#9A8574',
  },
  dark: {},
});
