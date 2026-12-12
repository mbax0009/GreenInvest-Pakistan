import type { OwnerImpactPayload } from './types';

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? '').replace(/\/$/, '');

export type OwnerImpactFilters = {
  city?: string;
  verdict?: string;
  usefulness?: string;
  limit?: number;
  offset?: number;
};

function queryString(filters: OwnerImpactFilters): string {
  const query = new URLSearchParams();
  if (filters.city) query.set('city', filters.city);
  if (filters.verdict) query.set('verdict', filters.verdict);
  if (filters.usefulness) query.set('usefulness', filters.usefulness);
  if (filters.limit !== undefined) query.set('limit', String(filters.limit));
  if (filters.offset !== undefined) query.set('offset', String(filters.offset));
  const value = query.toString();
  return value ? '?' + value : '';
}

async function ownerRequest<T>(
  path: string,
  token: string,
  filters: OwnerImpactFilters,
): Promise<T> {
  const response = await fetch(API_BASE + path + queryString(filters), {
    headers: {
      'Content-Type': 'application/json',
      'X-GreenInvest-Owner-Token': token,
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof body.detail === 'string'
        ? body.detail
        : 'The owner impact request could not be completed.',
    );
  }
  return body as T;
}

export function getOwnerImpact(
  token: string,
  filters: OwnerImpactFilters = {},
): Promise<OwnerImpactPayload> {
  return ownerRequest<OwnerImpactPayload>(
    '/api/owner/impact',
    token,
    filters,
  );
}

export async function downloadOwnerFeedback(
  token: string,
  filters: OwnerImpactFilters = {},
): Promise<Blob> {
  const response = await fetch(
    API_BASE + '/api/owner/impact/export.csv' + queryString(filters),
    { headers: { 'X-GreenInvest-Owner-Token': token } },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === 'string'
        ? body.detail
        : 'The feedback export could not be prepared.',
    );
  }
  return response.blob();
}
