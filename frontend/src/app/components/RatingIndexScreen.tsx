import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { ArrowLeft, Download, Save } from 'lucide-react';
import { toast } from 'sonner';

import {
  getRatingIndex,
  getRatingIndexPdf,
  putRatingIndex,
  scoreRatingIndex,
  type RatingAnswer,
  type RatingAnswersPayload,
  type RatingAnswerValue,
  type RatingIndexView,
  type RatingMetric,
  type RatingReport,
} from '../api/ratingIndex';
import { downloadBlob } from '../lib/downloadBlob';
import { getErrorMessage } from '../lib/errors';
import {
  answersPayload,
  isSet,
  managerAnswers,
  ratingPdfFallbackName,
  sourceChip,
  type SourceChipTone,
} from '../lib/ratingIndex';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Label } from './ui/label';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from './ui/alert-dialog';

const SCORE_DEBOUNCE_MS = 250;

const BAND_COLORS: Record<string, string> = {
  Excellent: '#16a34a',
  'Very Good': '#65a30d',
  Good: '#2563eb',
  Fair: '#d97706',
  Poor: '#dc2626',
  'Below Poor': '#991b1b',
};

const CHIP_CLASSES: Record<SourceChipTone, string> = {
  manager: 'border-[#bfdbfe] bg-[#dbeafe] text-[#1e40af]',
  budget: 'border-[#a7f3d0] bg-[#d1fae5] text-[#065f46]',
  default: 'border-[#fde68a] bg-[#fef3c7] text-[#92400e]',
};

function fingerprint(answers: RatingAnswersPayload, report: RatingReport): string {
  return JSON.stringify([answersPayload(answers), report.prepared_for, report.overview]);
}

function isStale(error: unknown): boolean {
  return Boolean(error && typeof error === 'object' && 'status' in error && error.status === 412);
}

function ScoreGauge({ total, band }: { total: number; band: string }) {
  const share = Math.min(Math.max(total, 0), 1000) / 1000;
  const angle = Math.PI * (1 - share);
  const arc = 'M 20 100 A 80 80 0 0 1 180 100';
  return (
    <svg viewBox="0 0 200 112" className="w-full" role="img" aria-label={`Rating ${total} of 1000, ${band}`}>
      <path d={arc} fill="none" stroke="#e5e5e5" strokeWidth="14" />
      <path
        d={arc}
        fill="none"
        stroke={BAND_COLORS[band] ?? '#111111'}
        strokeWidth="14"
        pathLength={1000}
        strokeDasharray={`${share * 1000} 1000`}
      />
      <line
        x1="100"
        y1="100"
        x2={100 + 66 * Math.cos(angle)}
        y2={100 - 66 * Math.sin(angle)}
        stroke="#111111"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="100" cy="100" r="5" fill="#111111" />
      <text x="20" y="111" fontSize="8" textAnchor="middle" fill="#737373">0</text>
      <text x="180" y="111" fontSize="8" textAnchor="middle" fill="#737373">1000</text>
    </svg>
  );
}

interface MetricRowProps {
  metric: RatingMetric;
  local: RatingAnswerValue | undefined;
  server: RatingAnswer | undefined;
  points: string | undefined;
  onChange: (key: string, value: RatingAnswerValue) => void;
}

function MetricRow({ metric, local, server, points, onChange }: MetricRowProps) {
  const key = metric.answer_key;
  // What the box shows while it has focus, so clearing it to retype doesn't snap back to the fallback.
  const [draft, setDraft] = useState<string | null>(null);
  // After a Reset the server still holds the old manager value until the next score call returns.
  const pending = !isSet(local) && server?.source === 'manager';
  const chip = pending
    ? { label: 'Updating…', tone: 'default' as const }
    : sourceChip(local, server, metric.kind === 'progress');
  const fallback = pending ? undefined : server?.value;
  const canConfirm = chip.tone === 'default' && fallback != null;

  let control;
  if (metric.kind === 'yes_no') {
    const current = isSet(local) ? local : fallback;
    control = (
      <div className="inline-flex overflow-hidden rounded-md border border-[#d4d4d4]" role="group" aria-label={metric.label}>
        {[true, false].map((option) => (
          <button
            key={String(option)}
            type="button"
            aria-pressed={current === option}
            onClick={() => onChange(key, option)}
            className={`cursor-pointer px-4 py-1.5 text-sm font-medium transition-colors first:border-r first:border-[#d4d4d4] ${
              current === option ? 'bg-[#111111] text-white' : 'bg-white text-[#525252] hover:bg-[#f5f5f5]'
            }`}
          >
            {option ? 'Yes' : 'No'}
          </button>
        ))}
      </div>
    );
  } else {
    // Walking Score is a 0-100 score; every other number answer is a percent.
    const value = draft ?? (local != null ? String(local) : typeof fallback === 'string' ? fallback : '');
    control = (
      <div className="flex items-center gap-1.5">
        {metric.kind === 'progress' ? (
          <span className="text-sm text-[#525252]">Last year&apos;s percent funded</span>
        ) : null}
        <Input
          type="number"
          inputMode="decimal"
          min={0}
          max={metric.kind === 'lookup' ? 100 : undefined}
          step="any"
          value={value}
          onChange={(e) => {
            setDraft(e.target.value);
            onChange(key, e.target.value === '' ? null : e.target.value);
          }}
          onBlur={() => setDraft(null)}
          className="w-28 bg-white"
          aria-label={metric.label}
        />
        {metric.id === 'vis_walk_score' ? null : <span className="text-sm text-[#525252]">%</span>}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 border-t border-[#f0f0f0] px-5 py-4 first:border-t-0 md:flex-row md:items-start md:justify-between">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <h3 className="text-sm font-semibold text-[#111111]">{metric.label}</h3>
          <span className="text-xs text-[#737373]">
            {points ?? '0'} / {metric.max_points} pts
          </span>
        </div>
        <p className="text-sm text-[#525252]">{metric.question}</p>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${CHIP_CLASSES[chip.tone]}`}>
            {chip.label}
          </span>
          {canConfirm ? (
            <button
              type="button"
              onClick={() => onChange(key, fallback)}
              aria-label={`Confirm ${metric.label}`}
              className="cursor-pointer text-xs text-[#525252] underline underline-offset-2 hover:text-[#111111]"
            >
              Confirm
            </button>
          ) : null}
          {local != null ? (
            <button
              type="button"
              onClick={() => onChange(key, null)}
              className="cursor-pointer text-xs text-[#525252] underline underline-offset-2 hover:text-[#111111]"
            >
              Reset
            </button>
          ) : null}
        </div>
      </div>
      <div className="shrink-0">{control}</div>
    </div>
  );
}

export function RatingIndexScreen() {
  const { id } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const hoaId = Number(id);
  const yearParam = Number(searchParams.get('year'));
  const queryYear = Number.isInteger(yearParam) && yearParam > 0 ? yearParam : null;

  const [view, setView] = useState<RatingIndexView | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [answers, setAnswers] = useState<RatingAnswersPayload>({});
  const [report, setReport] = useState<RatingReport>({ prepared_for: '', overview: '' });
  const [baseline, setBaseline] = useState('');
  const [scoreFailed, setScoreFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  // Every score request takes a number; a response that is not the latest is dropped.
  const scoreSeq = useRef(0);
  const scoreTimer = useRef<number | undefined>(undefined);
  // The latest answers, so two edits in one tick build on each other.
  const answersRef = useRef<RatingAnswersPayload>({});

  const applyView = useCallback((next: RatingIndexView) => {
    window.clearTimeout(scoreTimer.current);
    scoreSeq.current += 1;
    const saved = managerAnswers(next.answers);
    setView(next);
    answersRef.current = saved;
    setAnswers(saved);
    setReport(next.report);
    setBaseline(fingerprint(saved, next.report));
    setScoreFailed(false);
  }, []);

  const load = useCallback(
    async (year: number | null) => {
      if (!Number.isInteger(hoaId)) {
        setLoadError('HOA not found');
        return;
      }
      try {
        applyView(await getRatingIndex(hoaId, year));
      } catch (error) {
        setLoadError(getErrorMessage(error, 'Failed to load the Rating Index.'));
      }
    },
    [hoaId, applyView],
  );

  useEffect(() => {
    setView(null);
    setLoadError(null);
    void load(queryYear);
  }, [load, queryYear]);

  useEffect(() => () => window.clearTimeout(scoreTimer.current), []);

  const setAnswer = (key: string, value: RatingAnswerValue) => {
    if (!view) return;
    const next = { ...answersRef.current, [key]: value };
    answersRef.current = next;
    setAnswers(next);
    const year = view.year;
    window.clearTimeout(scoreTimer.current);
    // Bump now, so a score call already in flight can't land after this edit.
    const seq = ++scoreSeq.current;
    scoreTimer.current = window.setTimeout(() => {
      scoreRatingIndex(hoaId, year, answersPayload(next))
        .then((score) => {
          if (seq !== scoreSeq.current) return;
          setScoreFailed(false);
          setView((current) => (current ? { ...current, ...score } : current));
        })
        .catch(() => {
          if (seq === scoreSeq.current) setScoreFailed(true);
        });
    }, SCORE_DEBOUNCE_MS);
  };

  const dirty = view != null && fingerprint(answers, report) !== baseline;

  const save = async (): Promise<boolean> => {
    if (!view) return false;
    setSaving(true);
    try {
      applyView(
        await putRatingIndex(hoaId, view.year, view.version_int, {
          answers: answersPayload(answers),
          report,
        }),
      );
      toast.success('Rating saved.');
      return true;
    } catch (error) {
      if (isStale(error)) {
        toast.error('This rating was changed elsewhere. Reloaded the latest.');
        await load(view.year);
      } else {
        toast.error(getErrorMessage(error, 'Could not save the rating.'));
      }
      return false;
    } finally {
      setSaving(false);
    }
  };

  // The PDF renders the saved answers, so unsaved edits are saved first.
  const download = async () => {
    if (!view) return;
    setDownloading(true);
    try {
      if (dirty && !(await save())) return;
      const { blob, filename } = await getRatingIndexPdf(hoaId, view.year);
      downloadBlob(blob, filename ?? ratingPdfFallbackName(view.hoa.name, view.year));
    } catch (error) {
      toast.error(getErrorMessage(error, 'Could not download the Rating Index PDF.'));
    } finally {
      setDownloading(false);
    }
  };

  if (loadError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white">
        <p className="text-[#666666]">{loadError}</p>
      </div>
    );
  }

  if (!view) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-white">
        <p className="text-[#666666]">Loading Rating Index...</p>
      </div>
    );
  }

  const { result, unconfirmed, projection } = view;

  return (
    <div className="min-h-screen bg-[#fafafa]">
      <header className="sticky top-0 z-10 border-b border-[#e5e5e5] bg-white shadow-sm">
        <div className="flex flex-col gap-4 px-5 py-5 md:flex-row md:items-center md:justify-between md:px-8">
          <div className="flex min-w-0 items-center gap-4">
            <Link
              to={`/hoa/${hoaId}`}
              className="rounded-lg p-2 transition-colors hover:bg-[#f5f5f5] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#111111]"
              aria-label="Back to budget workspace"
            >
              <ArrowLeft className="h-5 w-5 text-[#525252]" />
            </Link>
            <div className="min-w-0">
              <h1 className="text-xl font-semibold text-[#111111]">Rating Index</h1>
              <p className="truncate text-sm text-[#737373]">
                {view.hoa.name} · {view.year}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {dirty ? <span className="text-sm text-[#92400e]">Unsaved changes</span> : null}
            <Button
              type="button"
              variant="outline"
              className="cursor-pointer"
              disabled={downloading || saving}
              onClick={() => (unconfirmed.length > 0 ? setConfirmOpen(true) : void download())}
            >
              <Download className="mr-1.5 h-4 w-4" />
              {downloading ? 'Preparing PDF…' : 'Download PDF'}
            </Button>
            <Button type="button" className="cursor-pointer" disabled={!dirty || saving} onClick={() => void save()}>
              <Save className="mr-1.5 h-4 w-4" />
              {saving ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-6 px-5 py-8 md:px-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-6">
          {view.categories.map((category) => (
            <section key={category.id} className="rounded-lg border border-[#e5e5e5] bg-white shadow-sm">
              <div className="flex items-baseline justify-between border-b border-[#e5e5e5] px-5 py-4">
                <h2 className="text-lg font-semibold text-[#111111]">{category.label}</h2>
                <span className="text-sm text-[#737373]">
                  {result.categories[category.id]?.score ?? 0} / {category.max}
                </span>
              </div>
              {view.metrics
                .filter((metric) => metric.category === category.id)
                .map((metric) => (
                  <MetricRow
                    key={metric.id}
                    metric={metric}
                    local={answers[metric.answer_key]}
                    server={view.answers[metric.answer_key]}
                    points={result.metric_points[metric.id]}
                    onChange={setAnswer}
                  />
                ))}
            </section>
          ))}

          <section className="space-y-4 rounded-lg border border-[#e5e5e5] bg-white p-5 shadow-sm">
            <h2 className="text-lg font-semibold text-[#111111]">Report</h2>
            <div className="space-y-1.5">
              <Label htmlFor="rating-prepared-for">Prepared for</Label>
              <Input
                id="rating-prepared-for"
                value={report.prepared_for}
                onChange={(e) => setReport({ ...report, prepared_for: e.target.value })}
                placeholder="Board of Directors"
                className="bg-white"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rating-overview">HOA overview</Label>
              <textarea
                id="rating-overview"
                value={report.overview}
                onChange={(e) => setReport({ ...report, overview: e.target.value })}
                rows={5}
                className="w-full rounded-md border border-[#d4d4d4] bg-white px-3 py-2 text-sm text-[#111111] outline-none focus-visible:border-[#a3a3a3] focus-visible:ring-[3px] focus-visible:ring-[#e5e5e5]"
              />
            </div>
          </section>
        </div>

        <aside className="space-y-4 self-start lg:sticky lg:top-28">
          <section className="rounded-lg border border-[#e5e5e5] bg-white p-5 shadow-sm">
            <ScoreGauge total={result.total} band={result.band} />
            <div className="mt-1 text-center">
              <p className="text-4xl font-semibold text-[#111111]">{result.total}</p>
              <p className="text-sm font-medium" style={{ color: BAND_COLORS[result.band] ?? '#111111' }}>
                {result.band}
              </p>
            </div>
            <div className="mt-5 space-y-3">
              {view.categories.map((category) => {
                const score = result.categories[category.id];
                const percent = score?.percent ?? 0;
                return (
                  <div key={category.id}>
                    <div className="flex justify-between text-xs text-[#525252]">
                      <span>{category.label}</span>
                      <span>{percent}%</span>
                    </div>
                    <div className="mt-1 h-2 overflow-hidden rounded-full bg-[#f0f0f0]">
                      <div
                        className="h-full rounded-full bg-[#111111] transition-[width]"
                        style={{ width: `${Math.min(Math.max(percent, 0), 100)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
            <p className="mt-5 text-sm text-[#525252]">
              {unconfirmed.length === 0
                ? 'Every answer is confirmed.'
                : `${unconfirmed.length} ${unconfirmed.length === 1 ? 'answer' : 'answers'} still on defaults`}
            </p>
            {scoreFailed ? (
              <p className="mt-2 text-sm text-[#b91c1c]">Could not update the score. Check the last answer.</p>
            ) : null}
          </section>

          {projection.length > 0 ? (
            <section className="rounded-lg border border-[#e5e5e5] bg-white p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-[#111111]">Projected score</h2>
              <div className="mt-3 grid grid-cols-5 gap-2">
                {projection.map((row) => (
                  <div key={row.year} className="rounded-md border border-[#e5e5e5] px-1 py-1.5 text-center">
                    <p className="text-[11px] text-[#737373]">{row.year}</p>
                    <p className="text-sm font-semibold text-[#111111]">{row.score}</p>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {!view.budget_data.available ? (
            <section className="rounded-lg border border-[#fde68a] bg-[#fffbeb] p-4 text-sm text-[#92400e]">
              <p className="font-medium">Budget data is unavailable</p>
              <p className="mt-1">
                {view.budget_data.reason || 'Budget-based answers fall back to manager answers.'}
              </p>
            </section>
          ) : null}
        </aside>
      </main>

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Download the Rating Index PDF?</AlertDialogTitle>
            <AlertDialogDescription>
              {unconfirmed.length} {unconfirmed.length === 1 ? 'answer is' : 'answers are'} still on
              defaults. Download anyway?
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={() => void download()}>Download anyway</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
