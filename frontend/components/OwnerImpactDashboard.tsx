'use client';

import { FormEvent, useState } from 'react';
import {
  downloadOwnerFeedback,
  getOwnerImpact,
  type OwnerImpactFilters,
} from '@/lib/owner-api';
import type {
  ImpactCount,
  OwnerFeedbackRecord,
  OwnerImpactPayload,
} from '@/lib/types';

const PAGE_SIZE = 100;

function number(value: number): string {
  return Math.round(value).toLocaleString('en-PK');
}

function dateTime(value: string | null): string {
  if (!value) return 'No records yet';
  return new Intl.DateTimeFormat('en-PK', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value));
}

function label(value: string): string {
  return value.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function MiniBars({ title, rows }: { title: string; rows?: ImpactCount[] }) {
  const total = (rows ?? []).reduce((sum, row) => sum + row.value, 0);
  return <article className='owner-mini-chart'>
    <h3>{title}</h3>
    {rows?.length && total > 0 ? <div>{rows.map((row) => {
      const rowPercent = row.value / total * 100;
      return <div className='owner-mini-row' key={row.label}>
        <span><b>{label(row.label)}</b><small>{Math.round(rowPercent)}%</small></span>
        <i><span style={{ width: (rowPercent === 0 ? 0 : Math.max(3, rowPercent)) + '%' }} /></i>
      </div>;
    })}</div> : <p>No recorded data yet.</p>}
  </article>;
}

function Answer({ name, value }: { name: string; value: string }) {
  return <span><small>{name}</small><b>{label(value)}</b></span>;
}

function FeedbackCard({ record }: { record: OwnerFeedbackRecord }) {
  const tone = record.verdict === 'INSTALL'
    ? 'install'
    : record.verdict === 'DO NOT INSTALL'
      ? 'decline'
      : 'conditional';
  return <article className='owner-feedback-card'>
    <header>
      <div><span className={'owner-verdict ' + tone}>{record.verdict}</span><span className='owner-city'>{record.city}</span></div>
      <time dateTime={record.submitted_at}>{dateTime(record.submitted_at)}</time>
    </header>
    <p className={record.comments ? '' : 'empty-comment'}>{record.comments || 'No optional comment provided.'}</p>
    <div className='owner-answer-grid'>
      <Answer name='Usefulness' value={record.usefulness} />
      <Answer name='Understanding' value={record.improved_understanding} />
      <Answer name='Considering solar' value={record.considering_solar} />
      <Answer name='Different system' value={record.different_system_intent} />
      <Answer name='Segment' value={record.customer_segment} />
      <Answer name='Journey' value={record.journey} />
    </div>
  </article>;
}

export function OwnerImpactDashboard() {
  const [token, setToken] = useState('');
  const [tokenDraft, setTokenDraft] = useState('');
  const [data, setData] = useState<OwnerImpactPayload | null>(null);
  const [filters, setFilters] = useState<OwnerImpactFilters>({});
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function load(
    accessToken: string,
    requestedOffset = offset,
    requestedFilters = filters,
  ) {
    setLoading(true);
    setError('');
    try {
      const payload = await getOwnerImpact(accessToken, {
        ...requestedFilters,
        limit: PAGE_SIZE,
        offset: requestedOffset,
      });
      setData(payload);
      setOffset(requestedOffset);
      setToken(accessToken);
      return true;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Owner impact data is unavailable.');
      return false;
    } finally {
      setLoading(false);
    }
  }

  async function unlock(event: FormEvent) {
    event.preventDefault();
    const candidate = tokenDraft.trim();
    if (!candidate) return;
    const accepted = await load(candidate, 0, {});
    if (accepted) setTokenDraft('');
  }

  async function exportCsv() {
    setError('');
    try {
      const blob = await downloadOwnerFeedback(token, filters);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'greeninvest-anonymous-feedback.csv';
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The export could not be prepared.');
    }
  }

  if (!data) return <section className='owner-lock' aria-labelledby='owner-lock-title'>
    <div className='owner-lock-mark' aria-hidden='true'>GI</div>
    <span className='section-index'>Private project evaluation</span>
    <h1 id='owner-lock-title'>Owner access required</h1>
    <p>Enter the private owner token to review consenting feedback. The token stays only in this page memory; it is not written to the URL, cookies, local storage, or session storage.</p>
    <form onSubmit={unlock}>
      <label><span>Owner access token</span><input
        type='password'
        autoComplete='off'
        value={tokenDraft}
        onChange={(event) => setTokenDraft(event.target.value)}
        disabled={loading}
      /></label>
      <button className='button button-calculate' type='submit' disabled={!tokenDraft.trim() || loading}>
        {loading ? 'Checking access...' : 'Unlock dashboard'}
      </button>
    </form>
    {error && <div className='form-error' role='alert'>{error}</div>}
    <small>Individual comments never appear on the public impact page.</small>
  </section>;

  const summary = data.summary;
  const feedback = data.feedback;
  const totals = summary.totals;
  const cityOptions = summary.distributions.cities ?? [];
  const last = Math.min(offset + feedback.records.length, feedback.total_filtered);

  return <div className='owner-dashboard'>
    <header className='owner-status'>
      <div><small>Impact storage</small><b><i />{summary.provider ?? summary.scope}</b></div>
      <div><small>Last completed analysis</small><b>{dateTime(summary.updated_at)}</b></div>
      <div className='owner-status-actions'>
        <button type='button' onClick={() => load(token)} disabled={loading}>{loading ? 'Refreshing...' : 'Refresh'}</button>
        <button type='button' className='owner-export' onClick={exportCsv}>Export CSV</button>
        <button type='button' onClick={() => { setToken(''); setData(null); }}>Lock</button>
      </div>
    </header>

    {error && <div className='owner-error' role='alert'>{error}</div>}

    <section className='owner-kpis' aria-label='Impact totals'>
      <article><small>Completed analyses</small><strong>{number(totals.completed_analyses)}</strong><p>Recorded recommendations and quote checks.</p></article>
      <article className='accent'><small>Consenting feedback</small><strong>{number(totals.feedback_responses)}</strong><p>Responses visible in this private inbox.</p></article>
      <article><small>Anonymous sessions</small><strong>{number(totals.anonymous_sessions)}</strong><p>Random browser sessions, not verified people.</p></article>
      <article><small>Cities represented</small><strong>{number(totals.cities_represented)}</strong><p>Distinct selected cities in recorded analyses.</p></article>
    </section>

    <section className='owner-overview'>
      <MiniBars title='Recommendation usefulness' rows={summary.feedback.usefulness} />
      <MiniBars title='Understanding improved' rows={summary.feedback.improved_understanding} />
      <MiniBars title='Recommendation outcomes' rows={summary.distributions.verdicts} />
      <MiniBars title='Cities represented' rows={summary.distributions.cities} />
    </section>

    <section className='owner-inbox'>
      <header>
        <div><span className='section-index'>Private feedback inbox</span><h2>Consenting responses</h2><p>Newest first. Comments are private; only aggregate counts can appear publicly.</p></div>
        <div className='owner-filters'>
          <label><span>Usefulness</span><select value={filters.usefulness ?? ''} onChange={(event) => setFilters((current) => ({ ...current, usefulness: event.target.value || undefined }))}>
            <option value=''>All responses</option><option value='yes'>Yes</option><option value='partly'>Partly</option><option value='no'>No</option>
          </select></label>
          <label><span>Verdict</span><select value={filters.verdict ?? ''} onChange={(event) => setFilters((current) => ({ ...current, verdict: event.target.value || undefined }))}>
            <option value=''>All verdicts</option><option value='INSTALL'>Install</option><option value='CONDITIONAL'>Conditional</option><option value='DO NOT INSTALL'>Do not install</option>
          </select></label>
          <label><span>City</span><select value={filters.city ?? ''} onChange={(event) => setFilters((current) => ({ ...current, city: event.target.value || undefined }))}>
            <option value=''>All represented cities</option>{cityOptions.map((row) => <option value={row.label} key={row.label}>{row.label}</option>)}
          </select></label>
          <button type='button' onClick={() => load(token, 0, filters)} disabled={loading}>Apply filters</button>
        </div>
      </header>

      {feedback.records.length ? <div className='owner-feedback-list'>{feedback.records.map((record, index) => <FeedbackCard record={record} key={record.submitted_at + '-' + index} />)}</div> : <div className='owner-empty'><h3>No feedback matches these filters.</h3><p>Clear one or more filters or wait for consenting responses.</p></div>}

      <footer className='owner-pagination'>
        <span>{feedback.total_filtered ? number(offset + 1) + '–' + number(last) + ' of ' + number(feedback.total_filtered) : '0 responses'}</span>
        <div><button type='button' disabled={offset === 0 || loading} onClick={() => load(token, Math.max(0, offset - PAGE_SIZE))}>Previous</button><button type='button' disabled={last >= feedback.total_filtered || loading} onClick={() => load(token, offset + PAGE_SIZE)}>Next</button></div>
      </footer>
    </section>

    <aside className='owner-privacy-note'><b>Privacy boundary</b><p>This view contains only consenting survey choices, optional comments, selected city, broad segment, journey, outcome, capacities, and approximate screened system value. It does not contain names, email addresses, IP addresses, account numbers, raw bills, monthly demand, budgets, roofs, appliance lists, or downloaded plans.</p></aside>
  </div>;
}
