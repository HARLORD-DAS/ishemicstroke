import React, { useEffect, useState } from 'react';
import { Database, FolderOpen, Upload } from 'lucide-react';
import { api } from '../services/api';

export default function DatasetAndUpload({ mode, onCaseActivated }) {
  const [datasets, setDatasets] = useState([]);
  const [selectedDataset, setSelectedDataset] = useState('isles-2022');
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Upload state
  const [caseLabel, setCaseLabel] = useState('');
  const [dwiFile, setDwiFile] = useState(null);
  const [adcFile, setAdcFile] = useState(null);
  const [flairFile, setFlairFile] = useState(null);
  const [expertMaskFile, setExpertMaskFile] = useState(null);
  const [uploading, setUploading] = useState(false);

  const loadDatasets = async () => {
    setLoading(true);
    setError(null);
    try {
      const ds = await api.getDatasets();
      setDatasets(ds.datasets || []);
      const defaultDs = ds.datasets?.find((d) => d.is_downloaded)?.id || 'isles-2022';
      setSelectedDataset(defaultDs);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDatasets();
  }, []);

  useEffect(() => {
    if (!selectedDataset) return;
    api
      .getDatasetCases(selectedDataset)
      .then((res) => setCases(res.cases || []))
      .catch((err) => setError(err.message));
  }, [selectedDataset]);

  const handleActivate = async (datasetCaseId) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.activateDatasetCase(datasetCaseId);
      onCaseActivated(res.case);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!dwiFile) {
      setError('DWI MRI volume (.nii, .nii.gz, or .mha) is required.');
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append('case_label', caseLabel || dwiFile.name.replace(/\.(nii\.gz|nii|mha)$/i, ''));
      fd.append('dwi', dwiFile);
      if (adcFile) fd.append('adc', adcFile);
      if (flairFile) fd.append('flair', flairFile);
      if (expertMaskFile) fd.append('expert_mask', expertMaskFile);
      const res = await api.uploadMriCase(fd);
      onCaseActivated(res.case);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const currentDatasetObj = datasets.find((d) => d.id === selectedDataset);

  if (mode === 'upload') {
    return (
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><Upload size={20} /> Stage 1 — Upload Brain MRI Scan</h2>
          <span className="badge badge-blue">Formats: .nii, .nii.gz, .mha</span>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        <form onSubmit={handleUpload} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div>
            <label className="field-label">Case Identifier / Label</label>
            <input
              className="input"
              type="text"
              value={caseLabel}
              onChange={(e) => setCaseLabel(e.target.value)}
              placeholder="e.g., ISLES22-TestCase-01"
            />
          </div>

          <div className="grid-2">
            <div>
              <label className="field-label">DWI MRI (Required, b=1000)</label>
              <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setDwiFile(e.target.files?.[0] || null)} required />
            </div>
            <div>
              <label className="field-label">ADC Map (Required for segmentation)</label>
              <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setAdcFile(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="field-label">FLAIR MRI (Optional; used by the full ensemble when supported)</label>
              <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setFlairFile(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="field-label">Expert Reference Mask (Optional; needed for quantitative evaluation)</label>
              <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setExpertMaskFile(e.target.files?.[0] || null)} />
            </div>
          </div>

          <div>
            <button className="btn btn-primary" type="submit" disabled={uploading}>
              <Upload size={16} />
              {uploading ? 'Validating & Preprocessing...' : 'Upload, Validate & Preprocess MRI'}
            </button>
          </div>
        </form>
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><Database size={20} /> Stage 1 — ISLES 2022 &amp; Sample Dataset Browser</h2>
          <button className="btn btn-secondary" onClick={loadDatasets} disabled={loading}>
            Refresh Dataset Index
          </button>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        <div className="grid-2" style={{ marginBottom: 14 }}>
          {datasets.map((ds) => (
            <div
              key={ds.id}
              onClick={() => setSelectedDataset(ds.id)}
              style={{
                border: selectedDataset === ds.id ? '2px solid var(--blue-700)' : '1px solid var(--border)',
                borderRadius: 10,
                padding: 14,
                cursor: 'pointer',
                background: selectedDataset === ds.id ? 'var(--blue-50)' : '#ffffff',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <strong style={{ color: 'var(--blue-900)' }}>{ds.name}</strong>
                <span className={`badge ${ds.is_downloaded ? 'badge-green' : 'badge-amber'}`}>
                  {ds.is_downloaded ? `${ds.total_cases} Indexed` : 'Not Downloaded'}
                </span>
              </div>
              <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: '6px 0' }}>{ds.description}</p>
              <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                Source:{' '}
                <a href={ds.source_url} target="_blank" rel="noreferrer">
                  {ds.source_url}
                </a>
              </div>
            </div>
          ))}
        </div>

        {currentDatasetObj && !currentDatasetObj.is_downloaded && (
          <div className="alert-box alert-warn">
            <strong>{currentDatasetObj.name} is not downloaded locally.</strong>{' '}
            {currentDatasetObj.download_instructions}
            <div style={{ marginTop: 8 }}>
              <code>python scripts/download_isles2022.py</code>
            </div>
          </div>
        )}

        {cases.length > 0 && (
          <table className="table">
            <thead>
              <tr>
                <th>Case Identifier</th>
                <th>Modalities</th>
                <th>Dimensions</th>
                <th>Spacing (mm)</th>
                <th>Orientation</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.case_id}>
                  <td><strong>{c.case_identifier}</strong></td>
                  <td>
                    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                      {c.modalities.dwi && <span className="badge badge-blue">DWI</span>}
                      {c.modalities.adc && <span className="badge badge-blue">ADC</span>}
                      {c.modalities.flair && <span className="badge badge-blue">FLAIR</span>}
                      {c.modalities.expert_mask ? (
                        <span className="badge badge-green">Expert Mask</span>
                      ) : (
                        <span className="badge badge-slate">No Mask</span>
                      )}
                    </div>
                  </td>
                  <td>{c.spatial_metadata?.dimensions?.join(' × ') || '—'}</td>
                  <td>{c.spatial_metadata?.voxel_spacing_mm?.join(' × ') || '—'}</td>
                  <td>{c.spatial_metadata?.orientation_codes?.join('') || '—'}</td>
                  <td>
                    <button
                      className="btn btn-primary"
                      style={{ padding: '6px 12px' }}
                      onClick={() => handleActivate(c.case_id)}
                      disabled={loading}
                    >
                      <FolderOpen size={14} /> Load &amp; Preprocess
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
