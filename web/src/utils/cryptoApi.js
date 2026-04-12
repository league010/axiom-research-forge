import request from './request';

const HTTP_STATUS_RE = /^\d{3}$/;

const isPlainObject = (value) => Boolean(value) && typeof value === 'object' && !Array.isArray(value);

const cryptoCollectionKeyCandidates = [
  'artifact_id',
  'report_id',
  'event_id',
  'research_run_id',
  'model_run_id',
  'paper_job_id',
  'run_id',
  'task_id',
  'id',
  'uri',
  'checksum',
];

export const normalizeCryptoObject = (payload) => {
  if (!isPlainObject(payload)) {
    return {};
  }

  if (isPlainObject(payload.data) && !Array.isArray(payload.data)) {
    return payload.data;
  }

  return payload;
};

export const normalizeCryptoList = (payload, keys = []) => {
  if (Array.isArray(payload)) {
    return payload;
  }

  if (!isPlainObject(payload)) {
    return [];
  }

  for (const key of keys) {
    if (Array.isArray(payload[key])) {
      return payload[key];
    }
  }

  if (Array.isArray(payload.data)) {
    return payload.data;
  }

  if (Array.isArray(payload.items)) {
    return payload.items;
  }

  if (Array.isArray(payload.rows)) {
    return payload.rows;
  }

  return [];
};

export const dedupeCryptoList = (items, keys = cryptoCollectionKeyCandidates) => {
  const seen = new Set();
  const deduped = [];

  for (const item of Array.isArray(items) ? items : []) {
    if (!isPlainObject(item)) {
      continue;
    }

    const key = keys.map((field) => item[field]).find((value) => value !== undefined && value !== null && value !== '');
    const serial = String(key != null ? key : JSON.stringify(item));
    if (seen.has(serial)) {
      continue;
    }

    seen.add(serial);
    deduped.push(item);
  }

  return deduped;
};

export const extractCryptoErrorMessage = (error) => {
  const payload = error?.response?.data || error?.data || error;
  return (
    payload?.detail?.errors?.length
      ? payload.detail.errors.join(' | ')
      : payload?.errors?.length
        ? payload.errors.join(' | ')
        : payload?.detail?.error || payload?.error || payload?.message || String(error)
  );
};

export const isNotFoundError = (error) => {
  const status = error?.response?.status || error?.status;
  if (HTTP_STATUS_RE.test(String(status || ''))) {
    return Number(status) === 404;
  }
  return false;
};

export const loadOptionalCryptoCollection = async (path, keys = []) => {
  try {
    const payload = await request({ url: path, method: 'get' });
    return normalizeCryptoList(payload, keys);
  } catch (error) {
    if (isNotFoundError(error)) {
      return [];
    }
    throw error;
  }
};

const loadCryptoCollectionCandidates = async (paths, keys = []) => {
  const results = await Promise.all(
    paths.map(async (path) => {
      try {
        const payload = await request({ url: path, method: 'get' });
        return normalizeCryptoList(payload, keys);
      } catch (error) {
        if (isNotFoundError(error)) {
          return [];
        }
        return [];
      }
    }),
  );

  return dedupeCryptoList(results.flat());
};

export const loadCryptoRunSidecar = async ({ routeBase, ownerType, ownerId }) => {
  if (!ownerId) {
    return { events: [], artifacts: [], reports: [] };
  }

  const ownerQuery = `owner_type=${encodeURIComponent(ownerType)}&owner_id=${encodeURIComponent(ownerId)}`;
  const routeQuery = `entity_type=${encodeURIComponent(ownerType)}&entity_id=${encodeURIComponent(ownerId)}`;

  const [events, artifacts, reports] = await Promise.all([
    loadCryptoCollectionCandidates(
      [
        `/api/crypto/${routeBase}/${ownerId}/events`,
        `/api/crypto/events/${ownerType}/${ownerId}`,
        `/api/crypto/events?${ownerQuery}`,
        `/api/crypto/events?${routeQuery}`,
      ],
      ['events', 'items', 'rows'],
    ),
    loadCryptoCollectionCandidates(
      [
        `/api/crypto/artifacts/${ownerType}/${ownerId}`,
        `/api/crypto/${routeBase}/${ownerId}/artifacts`,
        `/api/crypto/artifacts?${ownerQuery}`,
        `/api/crypto/artifacts?${routeQuery}`,
      ],
      ['artifacts', 'items', 'rows'],
    ),
    loadCryptoCollectionCandidates(
      [
        `/api/crypto/reports/${ownerType}/${ownerId}`,
        `/api/crypto/${routeBase}/${ownerId}/reports`,
        `/api/crypto/reports?${ownerQuery}`,
        `/api/crypto/reports?${routeQuery}`,
      ],
      ['reports', 'items', 'rows'],
    ),
  ]);

  return { events, artifacts, reports };
};

export const loadOptionalCryptoObject = async (path) => {
  try {
    const payload = await request({ url: path, method: 'get' });
    return normalizeCryptoObject(payload);
  } catch (error) {
    if (isNotFoundError(error)) {
      return {};
    }
    throw error;
  }
};
