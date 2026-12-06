import type { RatingAnswer, RatingAnswersPayload, RatingAnswerValue } from '../api/ratingIndex';

/** True when the manager has set a value. A cleared number input ('') counts as unset. */
export function isSet(value: RatingAnswerValue | undefined): value is boolean | string {
  return value !== undefined && value !== null && value !== '';
}

/** The manager's own answers from a GET or PUT body. Budget and default values stay on the server. */
export function managerAnswers(answers: Record<string, RatingAnswer>): RatingAnswersPayload {
  return Object.fromEntries(
    Object.entries(answers)
      .filter(([, answer]) => answer.source === 'manager')
      .map(([key, answer]) => [key, answer.value]),
  );
}

/** What the PUT and score calls send. Unset keys drop out and fall back to the budget value or the default. Sorted, so it also fingerprints. */
export function answersPayload(answers: RatingAnswersPayload): Record<string, boolean | string> {
  return Object.fromEntries(
    Object.entries(answers)
      .filter((entry): entry is [string, boolean | string] => isSet(entry[1]))
      .sort(([a], [b]) => a.localeCompare(b)),
  );
}

export type SourceChipTone = 'manager' | 'budget' | 'default';

/** The chip beside each question. A local edit wins at once, before the next score call returns. An optional question never asks to be confirmed. */
export function sourceChip(
  local: RatingAnswerValue | undefined,
  server: RatingAnswer | undefined,
  optional = false,
): { label: string; tone: SourceChipTone } {
  if (isSet(local)) return { label: 'You set this', tone: 'manager' };
  if (server?.source === 'budget') return { label: server.note || 'From budget', tone: 'budget' };
  return optional ? { label: 'Optional', tone: 'budget' } : { label: 'Default, please confirm', tone: 'default' };
}

export function filenameFromDisposition(header: string | null): string | null {
  const match = header?.match(/filename="?([^";]+)"?/i);
  return match ? match[1].trim() : null;
}

export function ratingPdfFallbackName(hoaName: string, year: number): string {
  const slug = hoaName.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 80).replace(/-$/, '') || 'hoa';
  return `${slug}-${year}-rating-index.pdf`;
}
