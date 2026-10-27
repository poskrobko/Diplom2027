// Типы REST API сервера — вручную по docs/contracts/03-backend-api.md (и 01-domain.md для профиля).

// ---------- Общие ----------
export type Role = 'tourist' | 'expert' | 'admin';
export type VisaRegime = 'none' | 'on_arrival' | 'evisa' | 'required';
export type ClimateCode = 'hot' | 'warm' | 'mild' | 'cool';
export type CriterionLevel = 'city' | 'hotel';
export type CriterionDirection = 'min' | 'max';
export type CriterionValueSource = 'expert' | 'computed' | 'catalog' | 'ai';

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ApiErrorBody {
  detail: string;
  code?: string;
  fields?: Record<string, string>;
}

// ---------- Конфигурация ----------
export type FeatureFlag =
  | 'saw' | 'vikor' | 'ahp' | 'sensitivity' | 'route' | 'ai_explanation' | 'profile_learning'
  | 'multi_profiles' | 'selection_compare' | 'kb_import' | 'osm_lookup' | 'kb_completeness' | 'catalog_map';

export interface AppConfig {
  edition: 'coursework' | 'diploma';
  features: Partial<Record<FeatureFlag, boolean>>;
  methods: string[];
}

export interface Health {
  status: string;
  db: string;
  ai_service: 'ok' | 'unavailable' | string;
}

// ---------- Аутентификация ----------
export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: User;
}

export interface LoginInput {
  email: string;
  password: string;
}
export interface RegisterInput extends LoginInput {
  full_name: string;
}

// ---------- Справочники ----------
export interface Criterion {
  code: string;
  name: string;
  description: string;
  level: CriterionLevel;
  direction: CriterionDirection;
  value_source: CriterionValueSource;
}
export interface AdminCriterion extends Criterion {
  id?: number;
  sort_order?: number;
  is_active: boolean;
}
export interface RefItem {
  id: number;
  code: string;
  name: string;
}
export interface CodeName {
  code: string;
  name: string;
}

// ---------- Каталог ----------
export interface CountryShort {
  id: number;
  name: string;
  iso_code: string;
  visa_regime: VisaRegime;
  visa_regime_label: string;
  cities_count: number;
  is_archived?: boolean;
}
export interface IdName {
  id: number;
  name: string;
}
export interface CityShort {
  id: number;
  name: string;
  country: IdName;
  description_short: string;
  avg_daily_cost_usd: number;
  flight_hours: number;
  is_archived?: boolean;
}
export interface Country extends CountryShort {
  currency_code: string;
  description: string;
  cities: CityShort[];
}
export interface ClimateMonth {
  month: number;
  avg_temp_c: number;
  precipitation_mm: number;
  sea_temp_c: number | null;
}
export interface CityScore {
  criterion_code: string;
  criterion_name: string;
  value: number;
}
export interface Hotel {
  id: number;
  city_id: number;
  name: string;
  stars: number;
  rating: number;
  price_per_night_usd: number;
  distance_center_km: number;
  latitude: number | null;
  longitude: number | null;
  description: string;
  is_demo: boolean;
  amenities: CodeName[];
  is_archived?: boolean;
}
export interface Attraction {
  id: number;
  city_id: number;
  name: string;
  description: string;
  category: CodeName;
  latitude: number | null;
  longitude: number | null;
  visit_duration_min: number;
  price_usd: number;
  popularity: number;
  opening_hours: string | null;
  is_archived?: boolean;
}
export interface CityDetail {
  id: number;
  name: string;
  country: IdName & { visa_regime: VisaRegime; visa_regime_label: string };
  latitude: number;
  longitude: number;
  description: string;
  avg_daily_cost_usd: number;
  flight_price_usd: number;
  flight_hours: number;
  climate: ClimateMonth[];
  scores: CityScore[];
  hotels: Hotel[];
  attractions: Attraction[];
  is_archived?: boolean;
}

// ---------- База знаний ----------
export interface CountryInput {
  name: string;
  iso_code: string;
  visa_regime: VisaRegime;
  currency_code: string;
  description: string;
}
export interface CityInput {
  country_id: number;
  name: string;
  latitude: number;
  longitude: number;
  description: string;
  avg_daily_cost_usd: number;
  flight_price_usd: number;
  flight_hours: number;
}
export interface HotelInput {
  city_id: number;
  name: string;
  stars: number;
  rating: number;
  price_per_night_usd: number;
  distance_center_km: number;
  latitude: number | null;
  longitude: number | null;
  description: string;
  amenity_codes: string[];
}
export interface AttractionInput {
  city_id: number;
  category_code: string;
  name: string;
  description: string;
  latitude: number | null;
  longitude: number | null;
  visit_duration_min: number;
  price_usd: number;
  popularity: number;
  opening_hours: string | null;
}
export interface ScoreInput {
  criterion_code: string;
  value: number;
}
export interface EmbeddingsStatus {
  total: number;
  up_to_date: number;
  stale: number;
  missing: number;
  model: string | null;
}
export interface EmbeddingsRebuildResult {
  processed: number;
  skipped: number;
  failed: number;
}

// ---------- Профиль ----------
export interface ProfileConstraints {
  month: number;
  nights: number;
  adults: number;
  children: number;
  budget_usd: number | null;
  visa_free_only: boolean;
  max_flight_hours: number | null;
  preferred_climate: ClimateCode | null;
  excluded_country_ids: number[];
}
export interface ProfileHotel {
  weights: Record<string, number>;
  min_stars: number | null;
  amenities: string[];
}
export interface ProfileInput {
  name: string;
  source: 'form' | 'text';
  constraints: ProfileConstraints;
  weights: Record<string, number>;
  interests_text: string;
  interest_categories: string[];
  hotel: ProfileHotel;
}
export interface Profile extends ProfileInput {
  id: number;
  created_at: string;
  updated_at: string;
}
export interface ProfileShort {
  id: number;
  name: string;
  source: 'form' | 'text';
  month: number;
  nights: number;
  updated_at: string;
}
/** Черновик может содержать не все поля — сервер присылает значения по умолчанию, но клиент страхуется. */
export type ProfileDraft = Partial<Omit<ProfileInput, 'constraints' | 'hotel'>> & {
  constraints?: Partial<ProfileConstraints>;
  hotel?: Partial<ProfileHotel>;
};
export interface ParseResult {
  draft: ProfileDraft;
  recognized: string[];
  notes: string[];
  mode: 'llm' | 'fallback';
  warning: string | null;
}

// ---------- Подбор ----------
export interface RunCriterion {
  code: string;
  name: string;
  direction: CriterionDirection;
  weight: number;
}
export interface CriterionValue {
  criterion_code: string;
  raw_value: number | null;
  display_value: string;
  normalized_value: number;
  weight: number;
  contribution: number;
}
export interface CityRef {
  id: number;
  name: string;
  country: IdName;
}
export interface RecommendationResult {
  rank: number;
  score: number;
  city: CityRef;
  values: CriterionValue[];
  strengths: string[];
  weaknesses: string[];
}
export interface ExcludedCity {
  city: CityRef;
  reason_code: string;
  reason_text: string;
}
export interface RecommendationRun {
  run_id: number;
  method: string;
  method_name: string;
  created_at: string;
  profile: Partial<ProfileInput> & { id?: number };
  criteria: RunCriterion[];
  results: RecommendationResult[];
  excluded: ExcludedCity[];
  explanation: string;
  explanation_mode: string;
  warnings: string[];
}
export interface RunShort {
  run_id: number;
  created_at: string;
  method: string;
  profile_name: string;
  top_city: string | CityRef | null;
}
export interface HotelResult {
  rank: number;
  score: number;
  hotel: Hotel;
  values: CriterionValue[];
}
export interface AttractionResult {
  attraction: Attraction;
  score: number;
  similarity: number | null;
  category_match: boolean;
}
export interface EstimatedCost {
  flight: number;
  lodging: number;
  daily: number;
  total: number;
}
export interface CityRecommendation {
  city: CityShort;
  hotels: HotelResult[];
  hotel_criteria: RunCriterion[];
  attractions: AttractionResult[];
  estimated_cost: EstimatedCost;
  warnings: string[];
}

// ---------- Подборки ----------
export interface SelectionInput {
  run_id: number;
  city_id: number;
  hotel_id: number | null;
  attraction_ids: number[];
  title?: string;
}
export interface SelectionShort {
  id: number;
  title: string;
  city: CityRef | CityShort;
  hotel_name: string | null;
  month: number;
  nights: number;
  created_at: string;
}
export interface Selection {
  id: number;
  title: string;
  city: CityShort;
  hotel: Hotel | null;
  attractions: { attraction: Attraction; position: number; match_score: number | null }[];
  month: number;
  nights: number;
  travelers: number;
  city_score: number | null;
  hotel_score: number | null;
  estimated_cost: EstimatedCost;
  explanation: string;
  created_at: string;
  run_id: number;
}

// ---------- Администрирование ----------
export interface AiLogEntry {
  id: number;
  created_at: string;
  user_email: string | null;
  operation: string;
  provider: string | null;
  model: string | null;
  status: 'ok' | 'fallback' | 'error';
  cached: boolean;
  latency_ms: number | null;
  error_text: string | null;
}
export interface AiLogStats {
  total: number;
  ok: number;
  fallback: number;
  error: number;
  avg_latency_ms: number | null;
  by_operation: Record<string, number | { total?: number; ok?: number; fallback?: number; error?: number }>;
}
export interface Backup {
  id: number;
  file_name: string;
  size_bytes: number | null;
  status: 'ok' | 'error';
  created_at: string;
  created_by_email: string | null;
}
export interface SystemInfo {
  edition: string;
  db: Record<string, unknown>;
  ai_service: {
    status: string;
    llm?: Record<string, unknown>;
    embeddings?: Record<string, unknown>;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}
