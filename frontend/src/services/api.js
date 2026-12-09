import { supabase } from './supabaseClient';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

async function authHeaders() {
  const headers = {};
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    const token = data?.session?.access_token;
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }
  return headers;
}

async function request(path, options = {}) {
  const headers = {
    ...(await authHeaders()),
    ...(options.headers || {}),
  };
  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  if (!resp.ok) {
    const err = new Error(
      typeof data?.detail === 'string'
        ? data.detail
        : data?.detail?.message || `HTTP ${resp.status}`
    );
    err.status = resp.status;
    err.payload = data?.detail;
    throw err;
  }
  return data;
}

export const api = {
  getHealth: () => request('/api/health'),
  getModelStatus: () => request('/api/model/status'),
  getDatasets: () => request('/api/datasets'),
  getDatasetCases: (datasetId) => request(`/api/datasets/${encodeURIComponent(datasetId)}/cases`),
  activateDatasetCase: (datasetCaseId) =>
    request('/api/cases/activate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_case_id: datasetCaseId }),
    }),
  getCase: (caseId) => request(`/api/cases/${encodeURIComponent(caseId)}`),
  interpretCase: (caseId) => request(`/api/cases/${encodeURIComponent(caseId)}/interpret`),
  uploadMriCase: (formData) =>
    request('/api/mri/upload', {
      method: 'POST',
      body: formData,
    }),
  preprocessCase: (caseId, alignToDwi = true) =>
    request('/api/mri/preprocess', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_id: caseId, align_to_dwi: alignToDwi }),
    }),
  segmentCase: (caseId, options = {}) =>
    request('/api/mri/segment', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        case_id: caseId,
        skull_strip: Boolean(options.skullStrip),
        fast: Boolean(options.fast),
        execution_mode: options.executionMode || 'auto',
      }),
    }),
  importPrediction: (caseId, file, sourceMode = 'imported_deepisles') => {
    const fd = new FormData();
    fd.append('case_id', caseId);
    fd.append('source_mode', sourceMode);
    fd.append('predicted_mask', file);
    return request('/api/mri/import-prediction', {
      method: 'POST',
      body: fd,
    });
  },
  getSlice: (params) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== '') {
        qs.set(k, String(v));
      }
    });
    return request(`/api/mri/slice?${qs.toString()}`);
  },
  get3DMesh: (caseId, maskSource, resultId = null) => {
    const qs = new URLSearchParams({ case_id: caseId, mask_source: maskSource });
    if (resultId) qs.set('result_id', resultId);
    return request(`/api/mri/mesh3d?${qs.toString()}`);
  },
  analyzeClinical: (payload) =>
    request('/api/clinical/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  computeEvaluation: (caseId, resultId = null) =>
    request('/api/evaluation/compute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_id: caseId, result_id: resultId }),
    }),
  listAnalyses: () => request('/api/analyses'),
  saveAnalysis: (payload) =>
    request('/api/analyses', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};
