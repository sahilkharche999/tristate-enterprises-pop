import { BASE_URL } from './config';
import { authHeaders, handleBlobResponse, handleResponse } from './http';
import { filenameFromDisposition } from '../lib/ratingIndex';

// Mirrors the Rating Index API contract. Decimals and percents (0-100) arrive
// as strings and stay strings; yes/no answers are booleans; null is no answer.

export type RatingCategoryId = 'administrative' | 'operating' | 'visual' | 'property' | 'reserve';
export type RatingAnswerValue = boolean | string | null;
export type RatingAnswerSource = 'manager' | 'budget' | 'default';

export interface RatingCategory {
  id: RatingCategoryId;
  label: string;
  max: number;
}

export interface RatingMetric {
  id: string;
  category: RatingCategoryId;
  label: string;
  question: string;
  max_points: string;
  punitive: boolean;
  kind: 'yes_no' | 'lookup' | 'percent_funded' | 'progress';
  answer_key: string;
  full_when: boolean | null;
  table: Array<[string, string]>;
  default: RatingAnswerValue;
}

export interface RatingAnswer {
  value: RatingAnswerValue;
  source: RatingAnswerSource;
  note: string | null;
}

export interface RatingCategoryResult {
  score: number;
  max: number;
  percent: number;
}

export interface RatingResult {
  year: number;
  total: number;
  band: string;
  categories: Record<RatingCategoryId, RatingCategoryResult>;
  metric_points: Record<string, string>;
}

export interface RatingProjectionYear {
  year: number;
  start_reserves: string;
  component_liability: string;
  expenses: string;
  interest: string;
  allocation: string;
  percent_funded: string;
  surplus: string;
  surplus_per_unit: string;
  score: number;
}

export interface RatingReport {
  prepared_for: string;
  overview: string;
}

/** The POST /score body; the GET and PUT bodies carry the same fields. */
export interface RatingScore {
  answers: Record<string, RatingAnswer>;
  unconfirmed: string[];
  result: RatingResult;
  projection: RatingProjectionYear[];
}

export interface RatingIndexView extends RatingScore {
  hoa: { id: number; name: string; city: string | null; units: number | null };
  year: number;
  version_int: number;
  categories: RatingCategory[];
  metrics: RatingMetric[];
  budget_data: { available: boolean; reason: string | null };
  report: RatingReport;
}

/** Manager answers keyed by answer_key. A missing or null key falls back to the budget value or the default. */
export type RatingAnswersPayload = Record<string, RatingAnswerValue>;

function ratingUrl(hoaId: number, year: number | null, suffix = ''): string {
  const qs = year != null ? `?year=${year}` : '';
  return `${BASE_URL}/hoa/${hoaId}/rating-index${suffix}${qs}`;
}

/** Without a year the backend picks the HOA's latest fiscal year. */
export async function getRatingIndex(hoaId: number, year: number | null): Promise<RatingIndexView> {
  const r = await fetch(ratingUrl(hoaId, year), { headers: authHeaders() });
  return handleResponse<RatingIndexView>(r);
}

/** A stale `version` gets HTTP 412. */
export async function putRatingIndex(
  hoaId: number,
  year: number,
  version: number,
  body: { answers: RatingAnswersPayload; report: RatingReport },
): Promise<RatingIndexView> {
  const r = await fetch(ratingUrl(hoaId, year), {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', 'If-Match': String(version), ...authHeaders() },
    body: JSON.stringify(body),
  });
  return handleResponse<RatingIndexView>(r);
}

/** Scores the answers without saving them. */
export async function scoreRatingIndex(
  hoaId: number,
  year: number,
  answers: RatingAnswersPayload,
): Promise<RatingScore> {
  const r = await fetch(ratingUrl(hoaId, year, '/score'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ answers }),
  });
  return handleResponse<RatingScore>(r);
}

/** Renders the saved answers. `filename` is null when the header is missing or not exposed. */
export async function getRatingIndexPdf(
  hoaId: number,
  year: number,
): Promise<{ blob: Blob; filename: string | null }> {
  const r = await fetch(ratingUrl(hoaId, year, '/pdf'), { headers: authHeaders() });
  const filename = filenameFromDisposition(r.headers.get('Content-Disposition'));
  return { blob: await handleBlobResponse(r), filename };
}
