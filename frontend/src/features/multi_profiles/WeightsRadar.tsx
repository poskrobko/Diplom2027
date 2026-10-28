import { Box } from '@mantine/core';
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from 'recharts';
import { CITY_CRITERIA } from '../../data/criteria';
import { SERIES } from '../../components/charts/palette';

/** Короткие подписи осей радара (полные названия не помещаются на маленькой диаграмме). */
const SHORT: Record<string, string> = {
  trip_cost: 'Стоимость',
  climate_comfort: 'Климат',
  beach: 'Пляж',
  culture: 'Культура',
  nature: 'Природа',
  gastronomy: 'Кухня',
  nightlife: 'Ночная жизнь',
  safety: 'Безопасность',
  family_friendly: 'С детьми',
  interests_match: 'Интересы',
  flight_time: 'Перелёт',
};

export interface RadarSeries {
  key: string;
  name: string;
  values: Record<string, number>;
  color?: string;
}

/** Радар важности критериев (0–5) или нормированных значений (0–1). */
export function WeightsRadar({
  series,
  height = 220,
  max = 5,
  codes = CITY_CRITERIA.map((c) => c.code),
  labels,
}: {
  series: RadarSeries[];
  height?: number;
  max?: number;
  codes?: string[];
  labels?: Record<string, string>;
}) {
  const data = codes.map((code) => {
    const row: Record<string, number | string> = { axis: labels?.[code] ?? SHORT[code] ?? code };
    for (const s of series) row[s.key] = s.values[code] ?? 0;
    return row;
  });
  return (
    <Box h={height} aria-label="Диаграмма важности критериев" role="img">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={data} outerRadius="70%">
          <PolarGrid stroke="#EAD9AE" />
          <PolarAngleAxis dataKey="axis" tick={{ fill: '#6B5646', fontSize: 11 }} />
          <PolarRadiusAxis domain={[0, max]} tick={false} axisLine={false} tickCount={max === 5 ? 6 : 5} />
          {series.map((s, i) => (
            <Radar
              key={s.key}
              name={s.name}
              dataKey={s.key}
              stroke={s.color ?? SERIES[i % SERIES.length]}
              fill={s.color ?? SERIES[i % SERIES.length]}
              fillOpacity={series.length > 1 ? 0.12 : 0.28}
              strokeWidth={2}
              isAnimationActive={false}
            />
          ))}
          {series.length > 1 && <Tooltip />}
        </RadarChart>
      </ResponsiveContainer>
    </Box>
  );
}
