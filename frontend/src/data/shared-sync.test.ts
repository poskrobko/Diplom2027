import { describe, expect, it } from 'vitest';
import sharedCriteria from '../../../shared/criteria.json';
import sharedReference from '../../../shared/reference.json';
import sharedTokens from '../../../shared/design-tokens.json';
import sharedFeatures from '../../../shared/features.json';
import { CRITERIA } from './criteria';
import { AMENITIES, ATTRACTION_CATEGORIES, CLIMATES, FEATURE_NAMES, PROFILE_DEFAULTS, VISA_REGIMES } from './reference';
import { tokens } from '../theme/tokens';

// Копии справочников во фронтенде должны совпадать с shared/*.json.
describe('синхронизация с shared/', () => {
  it('критерии совпадают с shared/criteria.json', () => {
    expect(CRITERIA).toEqual(sharedCriteria);
  });
  it('справочники совпадают с shared/reference.json', () => {
    expect(ATTRACTION_CATEGORIES).toEqual(sharedReference.attraction_categories);
    expect(AMENITIES).toEqual(sharedReference.amenities);
    expect(VISA_REGIMES).toEqual(sharedReference.visa_regimes);
    expect(CLIMATES).toEqual(sharedReference.climates);
    expect(PROFILE_DEFAULTS).toEqual(sharedReference.profile_defaults);
  });
  it('дизайн-токены совпадают с shared/design-tokens.json', () => {
    expect(tokens).toEqual(sharedTokens);
  });
  it('названия флагов совпадают с shared/features.json', () => {
    expect(FEATURE_NAMES).toEqual(sharedFeatures.features);
  });
});
