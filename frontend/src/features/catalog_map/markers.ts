// Собственные значки маркеров карты (SVG в палитре проекта) вместо стандартных png Leaflet.
import { textOn } from '../route/format';

export type MarkerKind = 'city' | 'hotel' | 'attraction' | 'stop';

export const MARKER_COLORS: Record<Exclude<MarkerKind, 'stop'>, string> = {
  city: '#FE5D26',
  hotel: '#FAA300',
  attraction: '#2a78d6',
};

// Контуры глифов — из набора Tabler Icons (MIT), сетка 24×24.
const GLYPHS: Record<'city' | 'hotel' | 'attraction', string> = {
  city: '<path d="M3 21h18M5 21V7l8-4v18M19 21V11l-6-4M9 9v.01M9 12v.01M9 15v.01M9 18v.01"/>',
  hotel: '<path d="M3 7v11m0-4h18m0 4v-8a2 2 0 0 0-2-2h-8v6"/><path d="M5 10a2 2 0 1 0 4 0a2 2 0 1 0-4 0"/>',
  attraction:
    '<path d="M12 17.75l-6.172 3.245l1.179-6.873l-5-4.867l6.9-1l3.086-6.253l3.086 6.253l6.9 1l-5 4.867l1.179 6.873z"/>',
};

function escapeXml(s: string): string {
  return s.replace(/[<>&"']/g, (ch) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;' })[ch] ?? ch);
}

/** Разметка SVG-«булавки»: цветная капля с глифом или номером остановки. */
export function markerSvg(kind: MarkerKind, color: string, number?: number): string {
  const fg = textOn(color);
  const inner =
    kind === 'stop'
      ? `<text x="16" y="20.5" text-anchor="middle" font-family="Nunito, Arial, sans-serif" font-size="${number && number > 9 ? 12 : 14}" font-weight="800" fill="${fg}">${escapeXml(String(number ?? ''))}</text>`
      : `<g transform="translate(7 6.5) scale(0.75)" fill="none" stroke="${fg}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${GLYPHS[kind]}</g>`;
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="42" viewBox="0 0 32 42" aria-hidden="true">` +
    `<path d="M16 1.5C8 1.5 1.5 7.8 1.5 15.6 1.5 26.4 16 40.5 16 40.5S30.5 26.4 30.5 15.6C30.5 7.8 24 1.5 16 1.5z" fill="${color}" stroke="#2E1F14" stroke-opacity=".45" stroke-width="1.5"/>` +
    inner +
    `</svg>`
  );
}
