// Дизайн-токены. Копия значений из shared/design-tokens.json (контракт 05-design.md §1–2).
// Синхронность с источником проверяется тестом src/data/shared-sync.test.ts.
export const tokens = {
  color: {
    primary: '#FE5D26',
    primaryStrong: '#C8400F',
    amber: '#FAA300',
    cream: '#FAEDCA',
    sun: '#F5DD61',
    surface: '#FFFBF2',
    ink: '#2E1F14',
    inkMuted: '#6B5646',
    border: '#EAD9AE',
    success: '#2F7D4F',
    danger: '#B3261E',
  },
  font: {
    heading: "'BYN Sign', Unbounded, system-ui, sans-serif",
    body: "'BYN Sign', Nunito, system-ui, sans-serif",
  },
  radius: { card: 12, control: 10, pill: 999 },
  space: [4, 8, 12, 16, 24, 32, 48],
  shadow: { card: '0 6px 24px rgba(46, 31, 20, .08)' },
} as const;

export type Tokens = typeof tokens;
