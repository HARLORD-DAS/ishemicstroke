import React, { useEffect, useState } from 'react';
import { Activity, AlertTriangle, Cpu, Play, Upload } from 'lucide-react';
import { api } from '../services/api';

export default function PreprocessingAndInference({
  mode,
  activeCase,
  onCaseUpdated,
  segResult,
  onSegmented,
}) {
  const [modelStatus, setModelStatus] = useState(null);
  const [skullStrip, setSkullStrip] = useState(false);
  const [fastMode, setFastMode] = useState(false);
  const [running, setRunning] = useState(false);
  const [errorDetail, setErrorDetail] = useState(null);
  const [importFile, setImportFile] = useState(null);

  const loadModelStatus = () => {
    api.getModelStatus().then(setModelStatus).catch(() => {});
  };

  useEffect(() => {
    loadModelStatus();
  }, []);

  const handlePreprocess = async () => {
    if (!activeCase) return;
    setRunning(true);
    setErrorDetail(null);
    try {
      const res = await api.preprocessCase(activeCase.case_id, true);
      onCaseUpdated(res.case);
    } catch (err) {
      setErrorDetail(err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleSegment = async () => {
    if (!activeCase) return;
    setRunning(true);
    setErrorDetail(null);
    try {
      const res = await api.segmentCase(activeCase.case_id, { skullStrip, fast: fastMode });
      onSegmented(res.result);
    } catch (err) {
      setErrorDetail(err.payload || err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleImportPrediction = async (e) => {
    e.preventDefault();
    if (!activeCase || !importFile) return;
    setRunning(true);
    setErrorDetail(null);
    try {
      const res = await api.importPrediction(activeCase.case_id, importFile, 'imported_deepisles');
      onSegmented(res.result);
      setImportFile(null);
    } catch (err) {
      setErrorDetail(err.message);
    } finally {
      setRunning(false);
    }
  };

  if (mode === 'analysis') {
    const meta = activeCase?.preprocessing_metadata;
    const refMeta = activeCase?.spatial_metadata;
    return (
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><Activity size={20} /> Stage 2 — MRI Validation, Alignment &amp; Preprocessing</h2>
          {activeCase && (
            <button className="btn btn-primary" onClick={handlePreprocess} disabled={running}>
              {running ? 'Running...' : 'Re-Run Canonical & DWI Alignment'}
            </button>
          )}
        </div>

        {!activeCase ? (
          <p style={{ color: 'var(--text-secondary)' }}>Load an ISLES 2022 case or upload MRI scans first.</p>
        ) : (
          <>
            <div className="grid-4" style={{ marginBottom: 14 }}>
              <div className="metric-box">
                <div className="metric-label">Dimensions</div>
                <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                  {refMeta?.dimensions?.join(' × ') || '—'}
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Voxel Spacing</div>
                <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                  {refMeta?.voxel_spacing_mm?.join(' × ') || '—'} mm
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Voxel Volume</div>
                <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                  {refMeta?.voxel_volume_mm3 ?? '—'} mm³
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Orientation</div>
                <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                  {refMeta?.orientation_codes?.join('') || 'RAS'}
                </div>
              </div>
            </div>

            {meta?.alignment && (
              <div style={{ marginBottom: 14 }}>
                <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)' }}>Modality Spatial Alignment (to DWI Grid)</h4>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Modality</th>
                      <th>Resampled</th>
                      <th>Output Grid</th>
                      <th>Notes / Interpolator</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(meta.alignment).map(([mod, info]) => (
                      <tr key={mod}>
                        <td><strong>{mod.toUpperCase()}</strong></td>
                        <td>{info.reference ? 'Reference' : info.resampled ? 'Yes' : 'Already Aligned'}</td>
                        <td>{info.output_size?.join(' × ') || info.dimensions?.join(' × ') || '—'}</td>
                        <td>{info.interpolator || info.reason || 'Canonical RAS DWI reference'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {meta?.intensity_normalization_stats && (
              <div>
                <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)' }}>Intensity Normalization Statistics</h4>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Modality</th>
                      <th>Min</th>
                      <th>P01</th>
                      <th>FG Mean</th>
                      <th>FG Std</th>
                      <th>P99</th>
                      <th>Max</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(meta.intensity_normalization_stats).map(([mod, st]) => (
                      <tr key={mod}>
                        <td><strong>{mod.toUpperCase()}</strong></td>
                        <td>{st.min}</td>
                        <td>{st.p01}</td>
                        <td>{st.fg_mean}</td>
                        <td>{st.fg_std}</td>
                        <td>{st.p99}</td>
                        <td>{st.max}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><Cpu size={20} /> Stage 3 &amp; 4 — Pretrained DeepISLES Inference</h2>
          <button className="btn btn-secondary" onClick={loadModelStatus}>Refresh Hardware Status</button>
        </div>

        {modelStatus && (
          <div style={{ marginBottom: 16 }}>
            <div className="grid-4" style={{ marginBottom: 12 }}>
              <div className="metric-box">
                <div className="metric-label">DeepISLES Repo</div>
                <div className="metric-value" style={{ fontSize: '1.05rem' }}>
                  {modelStatus.repo_cloned ? 'Cloned (Verified)' : 'Missing'}
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Local CUDA GPU</div>
                <div className="metric-value" style={{ fontSize: '1.05rem' }}>
                  {modelStatus.hardware?.cuda_available ? modelStatus.hardware.gpu_device : 'Not Available (CPU)'}
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Ensemble Weights</div>
                <div className="metric-value" style={{ fontSize: '1.05rem' }}>
                  {modelStatus.weights?.all_weights_present ? 'Ready' : 'Not Downloaded'}
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">Remote Colab GPU</div>
                <div className="metric-value" style={{ fontSize: '1.05rem' }}>
                  {modelStatus.remote_worker?.reachable
                    ? 'Connected'
                    : modelStatus.remote_inference_configured
                    ? 'Configured (Unreachable)'
                    : 'Not Configured'}
                </div>
              </div>
            </div>

            {modelStatus.blockers?.length > 0 && !modelStatus.remote_worker?.reachable && (
              <div className="alert-box alert-warn">
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700, marginBottom: 6 }}>
                  <AlertTriangle size={16} /> Local DeepISLES Execution Blockers Detected
                </div>
                <ul style={{ margin: '0 0 8px 18px', padding: 0 }}>
                  {modelStatus.blockers.map((b, i) => (
                    <li key={i}>{b}</li>
                  ))}
                </ul>
                <div>
                  <strong>Zero-Fake Guarantee:</strong> Cerebra never generates simulated AI masks. Run{' '}
                  <code>model/colab/DeepISLES_Colab_Worker.ipynb</code> on a free Google Colab T4 GPU and set{' '}
                  <code>DEEPISLES_REMOTE_URL</code>, or import an authentic DeepISLES NIfTI mask below.
                </div>
              </div>
            )}
          </div>
        )}

        <div className="grid-2">
          <div className="card" style={{ marginBottom: 0 }}>
            <h4 style={{ margin: '0 0 10px', color: 'var(--blue-900)' }}>Run DeepISLES Segmentation</h4>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 12 }}>
              <label style={{ fontSize: '0.86rem', display: 'flex', gap: 8, alignItems: 'center' }}>
                <input type="checkbox" checked={skullStrip} onChange={(e) => setSkullStrip(e.target.checked)} />
                Run HD-BET Skull Stripping (off for ISLES 2022 pre-stripped data)
              </label>
              <label style={{ fontSize: '0.86rem', display: 'flex', gap: 8, alignItems: 'center' }}>
                <input type="checkbox" checked={fastMode} onChange={(e) => setFastMode(e.target.checked)} />
                Fast Mode (single SEALS nnU-Net model instead of 3-model ensemble)
              </label>
            </div>
            <button
              className="btn btn-primary"
              onClick={handleSegment}
              disabled={!activeCase || running}
            >
              <Play size={15} /> {running ? 'Running DeepISLES...' : 'Run DeepISLES Inference'}
            </button>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h4 style={{ margin: '0 0 10px', color: 'var(--blue-900)' }}>Import Authentic DeepISLES Output Mask</h4>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 0 }}>
              If you executed DeepISLES on Google Colab, Docker, or Grand Challenge, import the resulting{' '}
              <code>lesion_msk.nii.gz</code> here for 2D/3D analysis and evaluation.
            </p>
            <form onSubmit={handleImportPrediction} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <input
                className="input"
                type="file"
                accept=".nii,.nii.gz,.gz,.mha"
                onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                style={{ flex: 1 }}
              />
              <button className="btn btn-secondary" type="submit" disabled={!activeCase || !importFile || running}>
                <Upload size={15} /> Import Mask
              </button>
            </form>
          </div>
        </div>

        {errorDetail && (
          <div className="alert-box alert-error" style={{ marginTop: 14 }}>
            <strong>DeepISLES Status:</strong>{' '}
            {typeof errorDetail === 'string' ? errorDetail : errorDetail.message}
          </div>
        )}

        {segResult && (
          <div className="alert-box alert-info" style={{ marginTop: 14 }}>
            <strong>AI-Predicted Lesion Mask Ready</strong> (Result ID: <code>{segResult.result_id}</code>) • Mode:{' '}
            <strong>{segResult.execution_mode}</strong> • AI Lesion Volume:{' '}
            <strong>{segResult.ai_volume?.volume_ml?.toFixed(3)} mL</strong> (
            {segResult.ai_volume?.voxel_count?.toLocaleString()} voxels)
          </div>
        )}
      </div>
    </div>
  );
}
