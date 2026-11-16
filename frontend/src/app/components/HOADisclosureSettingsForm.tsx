import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from 'react';
import { toast } from 'sonner';
import {
  type AssessmentIncreaseBracket,
  type BoardDeferralEntry,
  type FinancialPacketArchetype,
  type HOADisclosureFact,
  type HOADisclosureSettings,
  type OutstandingLoan,
  type ReserveFundingCandidates,
  type ReserveFundingSource,
  type SpecialAssessmentEntry,
  type SpecialAssessmentPool,
  type SpecialAssessmentPreview,
  getHOADisclosureSettings,
  putHOADisclosureSettings,
  listSpecialAssessmentPools,
  previewSpecialAssessment,
} from '../api/hoaSettings';
import { sameFactValue } from '../lib/disclosureFacts';
import { getErrorMessage } from '../lib/errors';
import {
  type DisclosureDefaultsTab,
  resolveDisclosureDefaultsTab,
} from '../lib/settingsNavigation';
import { HOALogoUploadControl } from './HOALogoUploadControl';
import { HOASignatureUploadControl } from './HOASignatureUploadControl';
import { Button } from './ui/button';

const REQUIRED_MONEY_FIELDS = new Set<string>([
  'reserve_funding_source',
]);

// Rates are stored as decimals (0.0225) but typed as percents (2.25).
const PERCENT_FIELDS = new Set<string>(['interest_rate_after_tax']);
const toPercent = (rate: number) => Number((rate * 100).toFixed(6));
const fromPercent = (percent: number) => Number((percent / 100).toFixed(8));

const LETTERHEAD_SCALAR_KEYS = new Set<string>([
  'management_company',
  'management_company_address',
  'management_company_phone',
  'management_company_fax',
  'management_company_web',
  'cpa_firm_name',
  'cpa_firm_address',
  'reserve_study_expert_name',
  'reserve_study_date',
  'letter_signed_by',
  'letter_date',
  'accountant_report_date',
  'reserve_funding_plan_date',
]);

const MONEY_SCALAR_KEYS = new Set<string>([
  'fund_balance_boy_operations',
  'monthly_assessment_per_unit_prior',
  'interest_rate_after_tax',
  'replacement_fund_monthly_assessment_per_unit',
  'approved_monthly_assessment_per_unit',
  'reserve_interest_income_override',
  'income_tax_provision_override',
  'reserve_liability_override',
  'annual_replacement_provision_override',
  'percent_funded_override',
  'reserve_funding_manual_amount',
]);

const TAB_LABELS: Record<DisclosureDefaultsTab, string> = {
  letterhead: 'Letterhead',
  money: 'Money defaults',
  section5570: '§5570 tables',
  forecast: 'Forecast',
  wording: 'Wording',
};

const TAB_INTROS: Record<DisclosureDefaultsTab, string> = {
  letterhead: 'Logo, management/CPA names, and letter dates for the PDF letterhead.',
  money:
    'Cash, funding source, and assessment money the package needs. Required fields are marked.',
  section5570: 'Special assessments, additional assessments, and outstanding loans for §5570.',
  forecast: '30-year escalation brackets and board-approved deferrals (advanced).',
  wording:
    'Legal wording controls live mostly on assessment rows and package language workbench. Use Advanced on §5570 rows for status language.',
};

/** Stable fingerprint of editable disclosure settings for dirty detection. */
function disclosureFingerprint(settings: HOADisclosureSettings): string {
  const {
    property_id: _p,
    has_logo: _h,
    has_signature: _s,
    reserve_funding_candidates: _c,
    ...writable
  } = settings;
  return JSON.stringify(writable);
}

const EMPTY_ASSESSMENT: SpecialAssessmentEntry = {
  due_date: '',
  amount_per_unit: 0,
  purpose: '',
};

// Special assessments are one-time by definition (see design.md Decision 7),
// so the form no longer collects/writes a recurring `frequency` — legacy
// stored values are left untouched and simply ignored on read.

// Native <input type="date"> uses YYYY-MM-DD; the stored/disclosed value is
// MM/DD/YYYY (task 5.1/5.5) — no third-party date-picker dependency needed,
// every evergreen browser already renders a calendar popup for type="date".
function mmddyyyyToInputValue(value: string): string {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value);
  if (!m) return '';
  const [, mm, dd, yyyy] = m;
  return `${yyyy}-${mm}-${dd}`;
}

function inputValueToMmddyyyy(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return '';
  const [, yyyy, mm, dd] = m;
  return `${mm}/${dd}/${yyyy}`;
}

const EMPTY_LOAN: OutstandingLoan = {
  balance: 0,
  lender: '',
  original_amount: null,
  interest_rate: null,
  payoff_date: null,
  purpose: null,
};

function parseList(raw: string | null | undefined): SpecialAssessmentEntry[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function parseAssessmentSchedule(raw: string | null | undefined): AssessmentIncreaseBracket[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function parseDeferrals(raw: string | null | undefined): BoardDeferralEntry[] {
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function parseCashByYear(raw: string | null | undefined): Record<string, number> {
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const out: Record<string, number> = {};
    for (const [year, amount] of Object.entries(parsed as Record<string, unknown>)) {
      const numeric = Number(amount);
      if (Number.isFinite(numeric)) out[year] = numeric;
    }
    return out;
  } catch {
    return {};
  }
}

function formatMoney(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—';
  return value.toLocaleString(undefined, {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function parseLoan(raw: string | null | undefined): OutstandingLoan | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? (parsed as OutstandingLoan) : null;
  } catch {
    return null;
  }
}

/** Where an uploaded file's value for a setting came from; offers Use when it differs. */
function DisclosureFactHint({
  fact,
  current,
  onUse,
}: {
  fact: HOADisclosureFact | undefined;
  current: unknown;
  onUse: (value: unknown) => void;
}) {
  if (!fact) return null;
  const source = fact.page != null ? `${fact.filename} p.${fact.page}` : fact.filename;
  return (
    <p className="mt-1 text-[11px] text-[#737373]" title={fact.quote ?? undefined}>
      {sameFactValue(current, fact.value) ? (
        `${fact.status === 'applied' ? 'From' : 'Matches'} ${source}`
      ) : (
        <>
          Found {fact.display} in {source}
          {fact.value != null ? (
            <>
              {' · '}
              <button
                type="button"
                onClick={() => onUse(fact.value)}
                className="font-medium text-[#111111] underline"
              >
                Use
              </button>
            </>
          ) : null}
        </>
      )}
    </p>
  );
}

export interface HOADisclosureSettingsFormHandle {
  /** Returns true on a successful save, false if it failed. The form reports
   * failures itself (toast, plus the inline error or, on a stale version, a
   * reload of the saved values); the parent Settings header button adds the
   * spinner + success toast. */
  save: () => Promise<boolean>;
  isDirty: () => boolean;
}

export type HOADisclosureSettingsFormProps = {
  hoaId: number;
  /** Package year for allocation previews (portfolio_year). */
  packageYear?: number;
  /** Controlled Disclosure Defaults sub-tab (from URL `tab=`). */
  activeTab?: DisclosureDefaultsTab | string | null;
  onTabChange?: (tab: DisclosureDefaultsTab) => void;
  /** When true, parent header owns Save — hide the form footer button. */
  hideLocalSave?: boolean;
  /** Fired when the form finishes loading (true) or resets / errors (false). */
  onReadyChange?: (ready: boolean) => void;
  /** Fired when dirty state relative to last load/save changes. */
  onDirtyChange?: (dirty: boolean) => void;
};

export const HOADisclosureSettingsForm = forwardRef<
  HOADisclosureSettingsFormHandle,
  HOADisclosureSettingsFormProps
>(function HOADisclosureSettingsForm(
  {
    hoaId,
    packageYear,
    activeTab: activeTabProp,
    onTabChange,
    hideLocalSave = false,
    onReadyChange,
    onDirtyChange,
  },
  ref,
) {
  const [settings, setSettings] = useState<HOADisclosureSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [internalTab, setInternalTab] = useState<DisclosureDefaultsTab>('money');
  const activeTab = resolveDisclosureDefaultsTab(activeTabProp ?? internalTab);
  const setActiveTab = (tab: DisclosureDefaultsTab) => {
    setInternalTab(tab);
    onTabChange?.(tab);
  };
  // Special-assessment pools of the approved setup (add-variable-special-assessments):
  // the operator links a §5570 row to one so its per-unit allocation comes from the
  // pool's basis. `previews` holds the last fetched allocation table per pool_key.
  const [specialPools, setSpecialPools] = useState<SpecialAssessmentPool[]>([]);
  const [previews, setPreviews] = useState<Record<string, SpecialAssessmentPreview>>({});
  // Number inputs are controlled. Number("0.") is 0, so a decimal like 0.025
  // snaps back to 0 while it is being typed. Keep the raw text until blur.
  const [numberDrafts, setNumberDrafts] = useState<Record<string, string>>({});
  // Bumped to re-read the saved settings after a stale-version (412) save.
  const [reloadKey, setReloadKey] = useState(0);
  const baselineRef = useRef<string | null>(null);
  const onReadyChangeRef = useRef(onReadyChange);
  const onDirtyChangeRef = useRef(onDirtyChange);
  onReadyChangeRef.current = onReadyChange;
  onDirtyChangeRef.current = onDirtyChange;

  useEffect(() => {
    setSettings(null);
    setError(null);
    setNumberDrafts({});
    baselineRef.current = null;
    onReadyChangeRef.current?.(false);
    onDirtyChangeRef.current?.(false);
    void getHOADisclosureSettings(hoaId)
      .then((next) => {
        setSettings(next);
        baselineRef.current = disclosureFingerprint(next);
        onDirtyChangeRef.current?.(false);
      })
      .catch((e) => {
        setError(e instanceof Error ? e.message : String(e));
        onReadyChangeRef.current?.(false);
      });
    void listSpecialAssessmentPools(hoaId)
      .then(setSpecialPools)
      .catch(() => setSpecialPools([]));
  }, [hoaId, reloadKey]);

  // After settings paint into the DOM, signal ready for field-reveal.
  useLayoutEffect(() => {
    if (settings) onReadyChangeRef.current?.(true);
  }, [settings]);

  useEffect(() => {
    if (!settings || baselineRef.current == null) return;
    const dirty = disclosureFingerprint(settings) !== baselineRef.current;
    onDirtyChangeRef.current?.(dirty);
  }, [settings]);

  // Must be defined before early returns so hook call count is stable per render.
  const save = useCallback(async (): Promise<boolean> => {
    if (!settings) return false;
    setSaving(true);
    setError(null);
    try {
      // property_id and has_logo are derived/read-only fields returned by GET;
      // the backend's _ALLOWED_FIELDS allowlist rejects unknown keys, so both
      // must be stripped before resending the full settings blob on save.
      // version_int goes back as If-Match instead.
      const {
        property_id: _propertyId,
        has_logo: _hasLogo,
        has_signature: _hasSig,
        reserve_funding_candidates: candidates,
        disclosure_facts: _facts,
        version_int: version,
        ...writable
      } = settings;
      const next = await putHOADisclosureSettings(hoaId, writable, version);
      setSettings({
        ...next,
        reserve_funding_candidates: next.reserve_funding_candidates ?? candidates,
      });
      setNumberDrafts({});
      baselineRef.current = disclosureFingerprint(next);
      onDirtyChangeRef.current?.(false);
      setSavedAt(new Date().toLocaleTimeString());
      return true;
    } catch (e) {
      const message = getErrorMessage(e, 'Failed to save settings. Please try again.');
      toast.error(message);
      if (e && typeof e === 'object' && 'status' in e && e.status === 412) {
        // An upload filled fields since this form loaded: show what is saved now.
        setReloadKey((key) => key + 1);
      } else {
        setError(message);
      }
      return false;
    } finally {
      setSaving(false);
    }
  }, [settings, hoaId]);

  const isDirty = useCallback(() => {
    if (!settings || baselineRef.current == null) return false;
    return disclosureFingerprint(settings) !== baselineRef.current;
  }, [settings]);

  useImperativeHandle(ref, () => ({ save, isDirty }), [save, isDirty]);

  if (error) return <p className="text-xs text-[#b91c1c]">{error}</p>;
  if (!settings) return <p className="text-sm text-[#737373]">Loading…</p>;

  const update = <K extends keyof HOADisclosureSettings>(k: K, v: HOADisclosureSettings[K]) =>
    setSettings((prev) => (prev ? { ...prev, [k]: v } : prev));

  const updateList = (
    key: 'special_assessments_json' | 'additional_assessments_needed_json',
    next: SpecialAssessmentEntry[],
  ) => update(key, JSON.stringify(next));

  const facts = settings.disclosure_facts ?? {};

  const handlePreviewAllocation = async (poolKey: string) => {
    // Preview reflects the SAVED total, so save first (the endpoint reads the
    // persisted special_assessments_json), then fetch the allocation table.
    await save();
    try {
      const preview = await previewSpecialAssessment(
        hoaId,
        poolKey,
        packageYear && packageYear > 0
          ? packageYear
          : new Date().getFullYear(),
      );
      setPreviews((prev) => ({ ...prev, [poolKey]: preview }));
    } catch (e) {
      setPreviews((prev) => ({
        ...prev,
        [poolKey]: { available: false, reason: e instanceof Error ? e.message : String(e) },
      }));
    }
  };

  const scalarFields: Array<[keyof HOADisclosureSettings, string, 'text' | 'number' | 'textarea']> = [
    ['management_company', 'Management company name', 'text'],
    ['management_company_address', 'Management company address', 'text'],
    ['management_company_phone', 'Phone', 'text'],
    ['management_company_fax', 'Fax', 'text'],
    ['management_company_web', 'Website', 'text'],
    ['cpa_firm_name', 'CPA firm name', 'text'],
    ['cpa_firm_address', 'CPA firm address (one line per row, e.g. street then city/state/zip)', 'textarea'],
    ['reserve_study_expert_name', 'Reserve study expert', 'text'],
    ['reserve_study_date', 'Reserve study report date (free text, e.g. "November 5, 2024")', 'text'],
    ['letter_signed_by', 'Letter signed by', 'text'],
    ['reserve_cash_balance_eoy_prior', 'Reserve cash balance (end of prior year)', 'number'],
    ['fund_balance_boy_operations', 'Operating fund balance at the start of the year (not reserves)', 'number'],
    ['monthly_assessment_per_unit_prior', 'Monthly assessment per unit (prior year)', 'number'],
    ['interest_rate_after_tax', 'Interest rate after tax (%, e.g. 2.25)', 'number'],
    ['replacement_fund_monthly_assessment_per_unit', 'Replacement fund monthly assessment per unit (30-year forecast base; blank = derive from reserve study ÷ units ÷ 12)', 'number'],
    ['approved_monthly_assessment_per_unit', 'Approved monthly assessment per unit (overrides derived; cents preserved)', 'number'],
    ['reserve_interest_income_override', 'Reserve interest income override (annual; blank = derive from budget or reserve study)', 'number'],
    ['income_tax_provision_override', 'Income tax provision override (annual; blank = derive from interest revenue)', 'number'],
    ['reserve_liability_override', 'Estimated reserve liability override (blank = sum of study components)', 'number'],
    ['annual_replacement_provision_override', 'Annual replacement provision override (P&L; blank = study components)', 'number'],
    ['percent_funded_override', 'Percent funded override (whole percent; blank = cash ÷ liability)', 'number'],
    ['reserve_funding_manual_amount', 'Reserve funding manual amount (annual; used when source = manual)', 'number'],
    ['letter_date', 'Cover-letter date (free text, e.g. "November 18, 2025")', 'text'],
    ['accountant_report_date', 'Accountants’ compilation report date (free text)', 'text'],
    ['reserve_funding_plan_date', 'Reserve funding plan date (free text)', 'text'],
  ];
  // Removed (drifting-puzzling-grove refactor) — these never change
  // year-over-year, so they live on the Property row (state, entity_type,
  // incorporation_year), are app-wide constants (letter_signed_by_title),
  // or are industry-standard defaults seeded once on DB init
  // (replacement_cost_increase_rate). Surfacing them per-package adds noise.

  const specialAssessments = parseList(settings.special_assessments_json);
  const additionalAssessments = parseList(settings.additional_assessments_needed_json);
  const loan = parseLoan(settings.outstanding_loan_json);

  const renderAssessmentEditor = (
    title: string,
    helpText: string,
    rows: SpecialAssessmentEntry[],
    key: 'special_assessments_json' | 'additional_assessments_needed_json',
    includePurpose: boolean,
  ) => (
    <div data-setting-field={key} className="space-y-2 border border-[#e5e5e5] rounded p-3">
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-sm font-semibold text-[#111]">{title}</h4>
          <p className="text-xs text-[#737373]">{helpText}</p>
        </div>
        <Button
          variant="outline"
          onClick={() => updateList(key, [...rows, { ...EMPTY_ASSESSMENT }])}
          className="text-xs"
        >
          + Add row
        </Button>
      </div>
      {rows.length === 0 ? (
        <p className="text-xs text-[#a3a3a3] italic">
          No rows — PDF will render &ldquo;None scheduled&rdquo;.
        </p>
      ) : (
        rows.map((row, i) => (
          <div key={i} className="space-y-1 border-l-2 border-[#e5e5e5] pl-2">
            <div
              className={`grid gap-2 ${includePurpose ? 'sm:grid-cols-[1fr_1fr_2fr_auto]' : 'sm:grid-cols-[1fr_1fr_auto]'}`}
            >
              <label className="block">
                <span className="block text-[10px] text-[#a3a3a3]">Due date</span>
                <input
                  type="date"
                  value={mmddyyyyToInputValue(row.due_date)}
                  onChange={(e) => {
                    const next = [...rows];
                    next[i] = { ...row, due_date: inputValueToMmddyyyy(e.target.value) };
                    updateList(key, next);
                  }}
                  className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                />
              </label>
              <label className="block">
                <span className="block text-[10px] text-[#a3a3a3]">Amount per unit ($)</span>
                <input
                  type="number"
                  step="0.01"
                  placeholder="e.g. 250.00"
                  // Show the placeholder (not a bare "0") for an untouched row:
                  // a fresh row defaults amount to 0, which would otherwise mask
                  // the field's meaning. 0 is not a meaningful assessment amount.
                  value={row.amount_per_unit || ''}
                  onChange={(e) => {
                    const next = [...rows];
                    next[i] = { ...row, amount_per_unit: Number(e.target.value) };
                    updateList(key, next);
                  }}
                  className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                />
              </label>
              {includePurpose ? (
                <label className="block">
                  <span className="block text-[10px] text-[#a3a3a3]">Purpose</span>
                  <input
                    placeholder="e.g. Roof replacement"
                    value={row.purpose}
                    onChange={(e) => {
                      const next = [...rows];
                      next[i] = { ...row, purpose: e.target.value };
                      updateList(key, next);
                    }}
                    className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                  />
                </label>
              ) : null}
              <Button
                variant="ghost"
                onClick={() => updateList(key, rows.filter((_, j) => j !== i))}
                className="text-xs text-[#b91c1c]"
              >
                Remove
              </Button>
            </div>
            {/* Variable special assessment (add-variable-special-assessments):
                enter a TOTAL and choose how to split it across the HOA's existing
                units — Equal / Square footage / Ownership %. No linked assessment
                category needed; the
                backend allocates from the approved setup's per-unit data. Advanced:
                if the DRE/CC&R defined a special-assessment category, link to it
                instead. "Preview allocation" shows the per-unit table. */}
            {key === 'special_assessments_json' ? (() => {
              const previewKey = row.pool_key
                || (row.allocation_basis ? `manual:${i}` : '');
              const canAllocate = Boolean(row.pool_key || row.allocation_basis);
              const preview = previewKey ? previews[previewKey] : undefined;
              return (
              <div className="mt-1 flex flex-wrap items-end gap-2 bg-[#fafafa] border border-[#eee] rounded p-2">
                {!row.pool_key ? (
                  <label className="block">
                    <span className="block text-[10px] text-[#a3a3a3]">Allocate total by</span>
                    <select
                      value={row.allocation_basis || ''}
                      onChange={(e) => {
                        const next = [...rows];
                        const v = e.target.value;
                        next[i] = {
                          ...row,
                          allocation_basis: v
                            ? (v as 'equal' | 'square_footage' | 'ownership_percentage')
                            : undefined,
                        };
                        updateList(key, next);
                      }}
                      className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                    >
                      <option value="">Flat per-unit (amount above)</option>
                      <option value="equal">Equal (total ÷ units)</option>
                      <option value="square_footage">Square footage</option>
                      <option value="ownership_percentage">Ownership %</option>
                    </select>
                  </label>
                ) : null}
                {specialPools.length > 0 && !row.allocation_basis ? (
                  <label className="block">
                    <span className="block text-[10px] text-[#a3a3a3]">
                      Or link a special-assessment category (DRE/CC&amp;R)
                    </span>
                    <select
                      value={row.pool_key || ''}
                      onChange={(e) => {
                        const next = [...rows];
                        next[i] = { ...row, pool_key: e.target.value || undefined };
                        updateList(key, next);
                      }}
                      className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                    >
                      <option value="">Not linked</option>
                      {specialPools.map((p) => (
                        <option key={p.pool_key} value={p.pool_key}>
                          {p.pool_name} — {p.allocation_method}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                <label className="block">
                  <span className="block text-[10px] text-[#a3a3a3]">Total amount ($)</span>
                  <input
                    type="number"
                    step="0.01"
                    placeholder="e.g. 120000.00"
                    disabled={!canAllocate}
                    value={row.total_amount ?? ''}
                    onChange={(e) => {
                      const next = [...rows];
                      next[i] = {
                        ...row,
                        total_amount: e.target.value === '' ? null : Number(e.target.value),
                      };
                      updateList(key, next);
                    }}
                    className="border border-[#d4d4d4] rounded px-2 py-1 text-sm disabled:bg-[#f5f5f5]"
                  />
                </label>
                <Button
                  variant="outline"
                  disabled={!canAllocate || !previewKey}
                  onClick={() => previewKey && void handlePreviewAllocation(previewKey)}
                  className="text-xs"
                >
                  Preview allocation
                </Button>
                {preview ? (
                  <div className="w-full mt-1">
                    {preview.available ? (
                      <table className="w-full text-xs border border-[#eee]">
                        <thead>
                          <tr className="text-[#737373]">
                            <th className="text-left px-2 py-0.5">Unit</th>
                            <th className="text-right px-2 py-0.5">Share</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(preview.allocations || []).map((a, k) => (
                            <tr key={k}>
                              <td className="px-2 py-0.5">{a.recipient_label}</td>
                              <td className="px-2 py-0.5 text-right">
                                ${a.amount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p className="text-[11px] text-[#b45309]">
                        {preview.reason || 'No allocation available.'}
                      </p>
                    )}
                  </div>
                ) : null}
              </div>
              );
            })() : null}
            {/* Phase 4.4 status + display-language fields per dre-driven-assessment-engine.
                Status drives the cover-letter §5300 + §5570 wording branches.
                Collapsed behind a disclosure toggle so the common case (amount +
                purpose + date) stays simple; these are the legal-disclosure
                controls Bob found confusing (June 29 sync). */}
            <details className="mt-1">
              <summary className="cursor-pointer text-[11px] text-[#737373] select-none">
                Advanced — legal disclosure (§5300 / §5570)
              </summary>
              <div className="mt-1 grid gap-2 sm:grid-cols-[1fr_1fr_2fr_auto]">
              <label className="flex flex-col gap-0.5 text-xs">
                <span className="text-[10px] text-[#a3a3a3]">Status</span>
                <select
                value={row.status || 'approved_scheduled'}
                onChange={(e) => {
                  const next = [...rows];
                  next[i] = { ...row, status: e.target.value as 'none' | 'approved_scheduled' | 'possible_disclosure_only' };
                  updateList(key, next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-xs"
              >
                <option value="approved_scheduled">Approved + scheduled</option>
                <option value="possible_disclosure_only">Possible (disclosure only)</option>
                <option value="none">None</option>
                </select>
              </label>
              <label className="flex flex-col gap-0.5 text-xs" title="Checking this adds the amount to the recipients' regular monthly assessment; unchecked, it's disclosed separately from the regular monthly schedule.">
                <span className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={row.included_in_regular_monthly || false}
                    onChange={(e) => {
                      const next = [...rows];
                      next[i] = { ...row, included_in_regular_monthly: e.target.checked };
                      updateList(key, next);
                    }}
                  />
                  Included in monthly
                </span>
                <span className="text-[10px] text-[#a3a3a3] leading-tight">
                  Checked: added to the regular monthly assessment.
                  Unchecked: disclosed as a separate one-time charge.
                </span>
              </label>
              <input
                placeholder="Disclosure language (for 'possible' status)"
                value={row.display_language || ''}
                onChange={(e) => {
                  const next = [...rows];
                  next[i] = { ...row, display_language: e.target.value };
                  updateList(key, next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-xs"
              />
              <input
                placeholder="Label (e.g. Courtyard repair)"
                value={row.label || ''}
                onChange={(e) => {
                  const next = [...rows];
                  next[i] = { ...row, label: e.target.value };
                  updateList(key, next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-xs"
              />
              </div>
            </details>
          </div>
        ))
      )}
    </div>
  );

  const renderLoanEditor = () => (
    <div
      data-setting-field="outstanding_loan_json"
      className="space-y-2 border border-[#e5e5e5] rounded p-3"
    >
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-sm font-semibold text-[#111]">Outstanding loan</h4>
          <p className="text-xs text-[#737373]">
            When blank, Note 8 renders &ldquo;no outstanding loans&rdquo;. Fill in to disclose an active loan.
          </p>
        </div>
        {loan ? (
          <Button
            variant="ghost"
            onClick={() => update('outstanding_loan_json', null)}
            className="text-xs text-[#b91c1c]"
          >
            Remove loan
          </Button>
        ) : (
          <Button
            variant="outline"
            onClick={() => update('outstanding_loan_json', JSON.stringify({ ...EMPTY_LOAN }))}
            className="text-xs"
          >
            + Add loan
          </Button>
        )}
      </div>
      <DisclosureFactHint
        fact={facts.outstanding_loan_json}
        current={loan}
        onUse={(found) => {
          // Keep the loan details the file didn't print.
          const printed = Object.entries(found as OutstandingLoan).filter(([, v]) => v != null);
          update(
            'outstanding_loan_json',
            JSON.stringify({ ...EMPTY_LOAN, ...loan, ...Object.fromEntries(printed) }),
          );
        }}
      />
      {loan ? (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {([
            ['balance', 'Outstanding balance', 'number'],
            ['lender', 'Lender', 'text'],
            ['original_amount', 'Original principal', 'number'],
            ['interest_rate', 'Interest rate (decimal, e.g. 0.045)', 'number'],
            ['payoff_date', 'Scheduled payoff date', 'text'],
            ['purpose', 'Purpose', 'text'],
          ] as Array<[keyof OutstandingLoan, string, 'number' | 'text']>).map(([k, label, type]) => (
            <label key={k} className="block text-sm">
              <span className="block text-xs text-[#737373] mb-1">{label}</span>
              <input
                type={type}
                step={type === 'number' ? 'any' : undefined}
                value={loan[k] === null || loan[k] === undefined ? '' : String(loan[k])}
                onChange={(e) => {
                  const next: OutstandingLoan = {
                    ...loan,
                    [k]: type === 'number'
                      ? (e.target.value === '' ? null : Number(e.target.value))
                      : (e.target.value === '' ? null : e.target.value),
                  };
                  update('outstanding_loan_json', JSON.stringify(next));
                }}
                className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
            </label>
          ))}
        </div>
      ) : null}
    </div>
  );

  const renderScalarFields = (keys: Set<string>) =>
    scalarFields
      .filter(([key]) => keys.has(key))
      .map(([key, label, type]) => (
        <div key={key} data-setting-field={key}>
          <label className="block text-sm">
            <span className="block text-xs text-[#737373] mb-1">
              {label}
              {REQUIRED_MONEY_FIELDS.has(key) ? (
                <span className="ml-1 font-semibold text-[#92400e]">Required for package</span>
              ) : null}
            </span>
            {type === 'textarea' ? (
              <textarea
                rows={2}
                value={settings[key] === null || settings[key] === undefined ? '' : String(settings[key])}
                onChange={(e) => update(key, e.target.value as never)}
                className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
            ) : (
              <input
                type={type}
                step={type === 'number' ? 'any' : undefined}
                inputMode={type === 'number' ? 'decimal' : undefined}
                value={
                  type === 'number' && numberDrafts[String(key)] !== undefined
                    ? numberDrafts[String(key)]
                    : settings[key] === null || settings[key] === undefined
                      ? ''
                      : PERCENT_FIELDS.has(String(key))
                        ? String(toPercent(Number(settings[key])))
                        : String(settings[key])
                }
                onChange={(e) => {
                  if (type !== 'number') {
                    update(key, e.target.value as never);
                    return;
                  }
                  const raw = e.target.value;
                  const draftKey = String(key);
                  const clearDraft = () =>
                    setNumberDrafts((prev) => {
                      if (!(draftKey in prev)) return prev;
                      const next = { ...prev };
                      delete next[draftKey];
                      return next;
                    });
                  if (raw === '') {
                    clearDraft();
                    const empty =
                      key === 'approved_monthly_assessment_per_unit' ||
                      key === 'reserve_interest_income_override' ||
                      key === 'income_tax_provision_override' ||
                      key === 'reserve_liability_override' ||
                      key === 'annual_replacement_provision_override' ||
                      key === 'percent_funded_override' ||
                      key === 'reserve_funding_manual_amount' ||
                      key === 'replacement_fund_monthly_assessment_per_unit'
                        ? null
                        : 0;
                    update(key, empty as never);
                    return;
                  }
                  if (!/^-?\d*\.?\d*$/.test(raw)) return;
                  setNumberDrafts((prev) => ({ ...prev, [draftKey]: raw }));
                  if (raw === '-' || raw === '.' || raw === '-.' || raw.endsWith('.')) return;
                  const parsed = Number(raw);
                  if (Number.isFinite(parsed)) {
                    update(key, (PERCENT_FIELDS.has(draftKey) ? fromPercent(parsed) : parsed) as never);
                  }
                }}
                onBlur={() => {
                  const draftKey = String(key);
                  setNumberDrafts((prev) => {
                    if (!(draftKey in prev)) return prev;
                    const next = { ...prev };
                    delete next[draftKey];
                    return next;
                  });
                }}
                className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
            )}
          </label>
          <DisclosureFactHint
            fact={facts[key]}
            current={settings[key]}
            onUse={(found) => update(key, found as never)}
          />
        </div>
      ));

  const forecastScheduleBlock = (() => {
    const schedule = parseAssessmentSchedule(settings.assessment_increase_schedule_json);
    const update_schedule = (next: AssessmentIncreaseBracket[]) =>
      update('assessment_increase_schedule_json', JSON.stringify(next));
    return (
      <div
        data-setting-field="assessment_increase_schedule_json"
        className="space-y-2 border border-[#e5e5e5] rounded p-3"
      >
        <div className="flex items-center justify-between">
          <div>
            <h4 className="text-sm font-semibold text-[#111]">
              Assessment escalation schedule (30-year forecast)
            </h4>
            <details className="mt-1">
              <summary className="cursor-pointer text-xs text-[#737373]">Why this matters</summary>
              <p className="mt-1 text-xs text-[#737373]">
                Year-bracket rates that escalate the replacement-fund monthly assessment in the
                30-year cash-flow forecast. Rate is decimal (0.03 = 3%).
              </p>
            </details>
          </div>
          <Button
            variant="outline"
            onClick={() =>
              update_schedule([...schedule, { start_year: 2026, end_year: 2035, rate: 0.03 }])
            }
            className="text-xs"
          >
            + Add bracket
          </Button>
        </div>
        <DisclosureFactHint
          fact={facts.assessment_increase_schedule_json}
          current={schedule}
          onUse={(found) => update_schedule(found as AssessmentIncreaseBracket[])}
        />
        {schedule.length === 0 ? (
          <p className="text-xs text-[#a3a3a3] italic">
            No brackets — assessment will not escalate over the 30-year window.
          </p>
        ) : (
          schedule.map((row, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
              <input
                type="number"
                placeholder="Start year"
                value={row.start_year ?? ''}
                onChange={(e) => {
                  const next = [...schedule];
                  next[i] = { ...row, start_year: Number(e.target.value) };
                  update_schedule(next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
              <input
                type="number"
                placeholder="End year"
                value={row.end_year ?? ''}
                onChange={(e) => {
                  const next = [...schedule];
                  next[i] = { ...row, end_year: Number(e.target.value) };
                  update_schedule(next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
              <input
                type="number"
                step="0.01"
                placeholder="Rate (%, e.g. 3)"
                value={row.rate == null ? '' : toPercent(row.rate)}
                onChange={(e) => {
                  const next = [...schedule];
                  next[i] = { ...row, rate: fromPercent(Number(e.target.value)) };
                  update_schedule(next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
              <Button
                variant="ghost"
                onClick={() => update_schedule(schedule.filter((_, j) => j !== i))}
                className="text-xs text-[#b91c1c]"
              >
                Remove
              </Button>
            </div>
          ))
        )}
      </div>
    );
  })();

  const forecastDeferralsBlock = (() => {
    const deferrals = parseDeferrals(settings.board_deferrals_json);
    const update_deferrals = (next: BoardDeferralEntry[]) =>
      update('board_deferrals_json', JSON.stringify(next));
    return (
      <div
        data-setting-field="board_deferrals_json"
        className="space-y-2 border border-[#e5e5e5] rounded p-3"
      >
        <div className="flex items-center justify-between">
          <div>
            <h4 className="text-sm font-semibold text-[#111]">
              Board-approved deferrals (30-year forecast)
            </h4>
            <p className="text-xs text-[#737373]">Usually empty.</p>
          </div>
          <Button
            variant="outline"
            onClick={() => update_deferrals([...deferrals, { year: 2026, amount: 0 }])}
            className="text-xs"
          >
            + Add deferral
          </Button>
        </div>
        {deferrals.length === 0 ? (
          <p className="text-xs text-[#a3a3a3] italic">
            No deferrals — full scheduled expenditures will flow into the forecast.
          </p>
        ) : (
          deferrals.map((row, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
              <input
                type="number"
                placeholder="Year"
                value={row.year ?? ''}
                onChange={(e) => {
                  const next = [...deferrals];
                  next[i] = { ...row, year: Number(e.target.value) };
                  update_deferrals(next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
              <input
                type="number"
                step="0.01"
                placeholder="Amount ($)"
                value={row.amount ?? ''}
                onChange={(e) => {
                  const next = [...deferrals];
                  next[i] = { ...row, amount: Number(e.target.value) };
                  update_deferrals(next);
                }}
                className="border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              />
              <Button
                variant="ghost"
                onClick={() => update_deferrals(deferrals.filter((_, j) => j !== i))}
                className="text-xs text-[#b91c1c]"
              >
                Remove
              </Button>
            </div>
          ))
        )}
      </div>
    );
  })();

  return (
    <div className="space-y-4">
      <p className="rounded-md border border-[#e5e5e5] bg-[#fafafa] px-3 py-2 text-sm text-[#525252]">
        <strong className="text-[#111111]">What this page is for:</strong> names, cash, reserve
        funding defaults, and letter dates the owner PDF uses. Values are saved on this HOA and{' '}
        <strong>prefill every package year</strong> until you edit them. Package year lives under{' '}
        <a className="underline" href={`/hoa/${hoaId}/settings?section=database`}>
          HOA Database
        </a>
        .
      </p>

      <div className="flex flex-wrap gap-2 border-b border-[#e5e5e5] pb-2">
        {(Object.keys(TAB_LABELS) as DisclosureDefaultsTab[]).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={
              activeTab === tab
                ? 'rounded-md bg-[#111111] px-3 py-1.5 text-xs font-medium text-white'
                : 'rounded-md border border-[#e5e5e5] bg-white px-3 py-1.5 text-xs font-medium text-[#525252] hover:bg-[#f5f5f5]'
            }
          >
            {TAB_LABELS[tab]}
          </button>
        ))}
      </div>

      <p className="text-sm text-[#525252]">{TAB_INTROS[activeTab]}</p>

      {activeTab === 'letterhead' ? (
        <div className="space-y-4">
          <HOALogoUploadControl
            hoaId={hoaId}
            hasLogo={settings.has_logo}
            logoMode={settings.letterhead_logo_mode ?? 'logo_and_text'}
            onChanged={(hasLogo) => setSettings({ ...settings, has_logo: hasLogo })}
            onLogoModeChanged={(mode) =>
              setSettings({ ...settings, letterhead_logo_mode: mode })
            }
          />
          <HOASignatureUploadControl
            hoaId={hoaId}
            hasSignature={Boolean(settings.has_signature)}
            onChanged={(hasSignature) =>
              setSettings({ ...settings, has_signature: hasSignature })
            }
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {renderScalarFields(LETTERHEAD_SCALAR_KEYS)}
          </div>
        </div>
      ) : null}

      {activeTab === 'money' ? (
        <div className="space-y-4">
          <p className="text-xs text-[#92400e]">
            Required for package: the reserve fund balance with its as-of date, and the reserve
            funding source.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {(() => {
              const cashYear =
                packageYear && packageYear > 0 ? packageYear : new Date().getFullYear();
              const cashByYear = parseCashByYear(settings.reserve_cash_by_fiscal_year_json);
              const yearCash =
                cashByYear[String(cashYear)] ?? settings.reserve_cash_balance_eoy_prior ?? 0;
              const updateYearCash = (amount: number, asOfDate: string | null) => {
                const nextMap = { ...cashByYear, [String(cashYear)]: amount };
                setSettings((prev) =>
                  prev
                    ? {
                        ...prev,
                        reserve_cash_balance_eoy_prior: amount,
                        reserve_cash_by_fiscal_year_json: JSON.stringify(nextMap),
                        reserve_cash_as_of_date: asOfDate,
                      }
                    : prev,
                );
              };
              return (
                <div
                  data-setting-field="reserve_cash_as_of_date"
                  className="sm:col-span-2 space-y-2 rounded border border-[#e5e5e5] p-3"
                >
                  <h4 className="text-sm font-semibold text-[#111]">
                    Reserve fund balance at the start of {cashYear}
                  </h4>
                  <p className="text-xs text-[#737373]">
                    Reserve cash on hand when {cashYear} opens, usually as of 12/31/{cashYear - 1}.
                    Undated amounts block generate.
                  </p>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {/* The zero-cash warning links here by this field name. */}
                    <label data-setting-field="reserve_cash_balance_eoy_prior" className="block text-sm">
                      <span className="block text-xs text-[#737373] mb-1">Reserve fund balance ($)</span>
                      <input
                        type="number"
                        step="any"
                        value={yearCash === 0 ? '' : String(yearCash)}
                        onChange={(e) =>
                          updateYearCash(
                            e.target.value === '' ? 0 : Number(e.target.value),
                            settings.reserve_cash_as_of_date,
                          )
                        }
                        className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                      />
                    </label>
                    <label className="block text-sm">
                      <span className="block text-xs text-[#737373] mb-1">As-of date</span>
                      <input
                        type="date"
                        value={settings.reserve_cash_as_of_date || ''}
                        onChange={(e) =>
                          updateYearCash(yearCash, e.target.value || null)
                        }
                        className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                      />
                    </label>
                  </div>
                  <DisclosureFactHint
                    fact={facts[`reserve_cash_by_fiscal_year_json:${cashYear}`]}
                    current={yearCash}
                    onUse={(found) => {
                      const fact = facts[`reserve_cash_by_fiscal_year_json:${cashYear}`];
                      updateYearCash(Number(found), fact?.as_of_date || settings.reserve_cash_as_of_date);
                    }}
                  />
                </div>
              );
            })()}
            {renderScalarFields(MONEY_SCALAR_KEYS)}
            <label data-setting-field="financial_packet_archetype" className="block text-sm">
              <span className="block text-xs text-[#737373] mb-1">
                Financial packet archetype
              </span>
              <select
                value={settings.financial_packet_archetype}
                onChange={(e) =>
                  update('financial_packet_archetype', e.target.value as FinancialPacketArchetype)
                }
                className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              >
                <option value="dual-fund">Dual-fund accountant statement</option>
                <option value="reserve-only">Reserve-only accountant statement</option>
              </select>
            </label>
            <label data-setting-field="reserve_funding_source" className="block text-sm sm:col-span-2">
              <span className="block text-xs text-[#737373] mb-1">
                Reserve funding source{' '}
                <span className="font-semibold text-[#92400e]">Required for package</span>
              </span>
              <select
                value={settings.reserve_funding_source || 'auto'}
                onChange={(e) =>
                  update('reserve_funding_source', e.target.value as ReserveFundingSource)
                }
                className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
              >
                <option value="auto">Income statement (default)</option>
                <option value="budget_allocation_line">
                  Budget &ldquo;Reserve = Allocation/Transfer&rdquo; line ÷ 12
                </option>
                <option value="reserve_study_provision">
                  Reserve study annual provision ÷ 12
                </option>
                <option value="manual">Manual override (use field above)</option>
              </select>
              {settings.reserve_funding_source === 'reserve_study_provision' ? (
                <p className="mt-1 text-xs text-[#92400e]">
                  Component provision can differ from the income-statement transfer when both exist.
                  Existing HOAs that already use this mode are left unchanged.
                </p>
              ) : null}
              {settings.reserve_funding_source !== 'auto' &&
              settings.reserve_funding_source !== 'budget_allocation_line' ? (
                <label className="mt-2 block text-sm">
                  <span className="block text-xs text-[#737373] mb-1">
                    Overwrite reason (required when source is not the income-statement transfer)
                  </span>
                  <input
                    value={settings.reserve_funding_overwrite_reason || ''}
                    onChange={(e) =>
                      update('reserve_funding_overwrite_reason', e.target.value || null)
                    }
                    className="w-full border border-[#d4d4d4] rounded px-2 py-1 text-sm"
                    placeholder="Why this amount differs from the budget transfer"
                  />
                </label>
              ) : null}
              {(() => {
                const candidates: ReserveFundingCandidates = settings.reserve_funding_candidates ?? {
                  budget: null,
                  study: null,
                  provision: null,
                };
                return (
                  <dl className="mt-2 grid grid-cols-3 gap-2 text-xs text-[#525252]">
                    <div>
                      <dt className="text-[#737373]">Budget transfer</dt>
                      <dd className="font-medium text-[#111]">{formatMoney(candidates.budget)}</dd>
                    </div>
                    <div>
                      <dt className="text-[#737373]">Study calendar</dt>
                      <dd className="font-medium text-[#111]">{formatMoney(candidates.study)}</dd>
                    </div>
                    <div>
                      <dt className="text-[#737373]">Component provision</dt>
                      <dd className="font-medium text-[#111]">{formatMoney(candidates.provision)}</dd>
                    </div>
                  </dl>
                );
              })()}
            </label>
            <label className="flex items-start gap-2 text-sm sm:col-span-2">
              <input
                type="checkbox"
                checked={Boolean(settings.use_study_funding_calendar)}
                onChange={(e) => update('use_study_funding_calendar', e.target.checked)}
                className="mt-1"
              />
              <span>
                Use extracted study funding calendar for year 1+ of the 30-year plan
                <span className="block text-xs text-[#737373]">
                  Year 0 still prints the adopted contribution. Empty calendars block generate.
                </span>
              </span>
            </label>
          </div>
        </div>
      ) : null}

      {activeTab === 'section5570' ? (
        <div className="space-y-4">
          {renderAssessmentEditor(
            'Special assessments scheduled (§5570 item 2)',
            'Already-approved special assessments. Each row prints in the §5570 disclosure summary; cents preserved.',
            specialAssessments,
            'special_assessments_json',
            true,
          )}
          {renderAssessmentEditor(
            'Additional assessments needed (§5570 item 4)',
            'Future assessments needed to keep reserves sufficient. No "purpose" column on this form.',
            additionalAssessments,
            'additional_assessments_needed_json',
            false,
          )}
          {renderLoanEditor()}
        </div>
      ) : null}

      {activeTab === 'forecast' ? (
        <div className="space-y-4">
          {forecastScheduleBlock}
          {forecastDeferralsBlock}
        </div>
      ) : null}

      {activeTab === 'wording' ? (
        <div className="space-y-3 rounded-lg border border-[#e5e5e5] bg-[#fafafa] p-4 text-sm text-[#525252]">
          <p>
            Package language / boilerplate edits live in the Package Language workbench (Settings
            tools path). §5570 legal status language is under each assessment row&rsquo;s{' '}
            <strong>Advanced — legal disclosure</strong> toggle on the §5570 tables tab.
          </p>
          <p className="text-xs text-[#737373]">
            Letter signature name and dates are on the Letterhead tab.
          </p>
        </div>
      ) : null}

      {!hideLocalSave ? (
        <div className="flex items-center gap-3">
          <Button onClick={save} disabled={saving} className="bg-[#111] text-white hover:bg-[#262626]">
            {saving ? 'Saving…' : 'Save changes'}
          </Button>
          {savedAt ? <span className="text-xs text-[#737373]">Saved at {savedAt}</span> : null}
        </div>
      ) : savedAt ? (
        <p className="text-xs text-[#737373]">Saved at {savedAt}</p>
      ) : null}
    </div>
  );
});
