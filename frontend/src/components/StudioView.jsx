import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Database,
  FileCheck2,
  HeartPulse,
  Save,
  Sparkles,
  Upload,
} from 'lucide-react';
import { api } from '../services/api';
import ClinicalModule from './ClinicalModule';
import { EvaluationPanel } from './EvaluationAndReport';
import LesionViewer3D from './LesionViewer3D';
import MriViewer2D from './MriViewer2D';

export default function StudioView({
  activeCase,
  onCaseReady,
  interpretation,
  onInterpretationReady,
  segResult,
  onSegmented,
  clinicalResult,
  onClinicalAnalyzed,
  evalResult,
  onEvaluated,
  onNotify,
}) {
  const [inputMode, setInputMode] = useState('upload');
  const [caseLabel, setCaseLabel] = useState('');
  const [dwiFile, setDwiFile] = useState(null);
  const [adcFile, setAdcFile] = useState(null);
  const [flairFile, setFlairFile] = useState(null);
  const [expertMaskFile, setExpertMaskFile] = useState(null);

  const [datasetCases, setDatasetCases] = useState([]);
  const [selectedDatasetCase, setSelectedDatasetCase] = useState('');
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState(null);
  const [importMaskFile, setImportMaskFile] = useState(null);
  const [activeSubPanel, setActiveSubPanel] = useState('imaging');

  useEffect(() => {
    Promise.all([
      api.getDatasetCases('isles-2022').catch(() => ({ cases: [] })),
      api.getDatasetCases('deepisles-sample').catch(() => ({ cases: [] })),
    ]).then(([isles, sample]) => {
      const combined = [...(isles.cases || []), ...(sample.cases || [])];
      setDatasetCases(combined);
      if (combined.length > 0 && !selectedDatasetCase) {
        setSelectedDatasetCase(combined[0].case_id);
      }
    });
  }, []);

  const runFullInterpretation = async (loadedCase) => {
    const interp = await api.interpretCase(loadedCase.case_id);
    onInterpretationReady(interp);

    // Run DeepISLES segmentation automatically if GPU/Colab worker is connected
    try {
      const seg = await api.segmentCase(loadedCase.case_id, { skullStrip: false, fast: false });
      onSegmented(seg.result);
      if (loadedCase.has_expert_mask) {
        const ev = await api.computeEvaluation(loadedCase.case_id, seg.result.result_id);
        onEvaluated(ev);
      }
    } catch {
      // Fall back smoothly to DWI/ADC screening & dataset findings when GPU worker isn't active
    }
  };

  const handleAnalyzeUpload = async (e) => {
    e.preventDefault();
    if (!dwiFile && !adcFile && !flairFile) {
      setError('Please choose at least one MRI scan file (.nii, .nii.gz, .mha, .dcm, or DICOM .zip).');
      return;
    }
    setProcessing(true);
    setError(null);
    try {
      const firstFile = dwiFile || adcFile || flairFile;
      const cleanLabel =
        caseLabel.trim() || firstFile.name.replace(/\.(nii\.gz|nii|mha|dcm|zip)$/i, '');
      const fd = new FormData();
      fd.append('case_label', cleanLabel);
      if (dwiFile) fd.append('dwi', dwiFile);
      if (adcFile) fd.append('adc', adcFile);
      if (flairFile) fd.append('flair', flairFile);
      if (expertMaskFile) fd.append('expert_mask', expertMaskFile);

      const res = await api.uploadMriCase(fd);
      onCaseReady(res.case);
      await runFullInterpretation(res.case);
      setActiveSubPanel('imaging');
      onNotify(`MRI scan analyzed: ${res.case.case_label}`);
    } catch (err) {
      setError(err.message || 'Could not process the uploaded MRI file.');
    } finally {
      setProcessing(false);
    }
  };

  const handleAnalyzeDatasetCase = async () => {
    if (!selectedDatasetCase) return;
    setProcessing(true);
    setError(null);
    try {
      const res = await api.activateDatasetCase(selectedDatasetCase);
      onCaseReady(res.case);
      await runFullInterpretation(res.case);
      setActiveSubPanel('imaging');
      onNotify(`Loaded & analyzed case: ${res.case.case_label}`);
    } catch (err) {
      setError(err.message || 'Failed to load dataset case.');
    } finally {
      setProcessing(false);
    }
  };

  const handleImportMask = async (e) => {
    e.preventDefault();
    if (!activeCase || !importMaskFile) return;
    setProcessing(true);
    setError(null);
    try {
      const res = await api.importPrediction(activeCase.case_id, importMaskFile, 'imported_deepisles');
      onSegmented(res.result);
      setImportMaskFile(null);
      if (activeCase.has_expert_mask) {
        const ev = await api.computeEvaluation(activeCase.case_id, res.result.result_id);
        onEvaluated(ev);
      }
      onNotify('Segmentation mask attached and evaluated.');
    } catch (err) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  };

  const handleSaveCase = async () => {
    await api.saveAnalysis({
      title: `Cerebra Assessment — ${activeCase?.case_label || 'Clinical Case'}`,
      case_id: activeCase?.case_id || null,
      case_label: activeCase?.case_label || null,
      result_id: segResult?.result_id || null,
      ai_volume_ml: segResult?.ai_volume?.volume_ml ?? null,
      expert_volume_ml: activeCase?.expert_volume?.volume_ml ?? null,
      clinical_abnormal_count: clinicalResult?.abnormal_count ?? null,
      dice_similarity: evalResult?.dice_similarity ?? null,
    });
    onNotify('Assessment saved to history.');
  };

  return (
    <div>
      {/* Unified Input Card */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title"><Sparkles size={20} /> Stroke MRI &amp; Clinical Assessment</h2>
            <div style={{ fontSize: '0.83rem', color: 'var(--text-secondary)' }}>
              Upload brain MRI files (.nii, .nii.gz, .mha, .dcm, or DICOM .zip) or select a dataset case to detect findings, view 2D/3D brain reconstructions, and combine clinical parameters.
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              className={`btn ${inputMode === 'upload' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setInputMode('upload')}
            >
              <Upload size={15} /> Upload MRI Scan
            </button>
            <button
              type="button"
              className={`btn ${inputMode === 'dataset' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setInputMode('dataset')}
            >
              <Database size={15} /> Dataset Cases
            </button>
          </div>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        {inputMode === 'upload' ? (
          <form onSubmit={handleAnalyzeUpload} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="grid-4">
              <div>
                <label className="field-label">Patient / Case Name</label>
                <input
                  className="input"
                  type="text"
                  value={caseLabel}
                  onChange={(e) => setCaseLabel(e.target.value)}
                  placeholder="e.g. Case-01"
                />
              </div>
              <div>
                <label className="field-label">DWI Scan</label>
                <input className="input" type="file" onChange={(e) => setDwiFile(e.target.files?.[0] || null)} />
                {dwiFile && <span style={{ fontSize: '0.75rem', color: 'var(--blue-700)' }}>{dwiFile.name}</span>}
              </div>
              <div>
                <label className="field-label">ADC Map</label>
                <input className="input" type="file" onChange={(e) => setAdcFile(e.target.files?.[0] || null)} />
                {adcFile && <span style={{ fontSize: '0.75rem', color: 'var(--blue-700)' }}>{adcFile.name}</span>}
              </div>
              <div>
                <label className="field-label">FLAIR Scan</label>
                <input className="input" type="file" onChange={(e) => setFlairFile(e.target.files?.[0] || null)} />
                {flairFile && <span style={{ fontSize: '0.75rem', color: 'var(--blue-700)' }}>{flairFile.name}</span>}
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <label className="field-label" style={{ margin: 0 }}>Expert Lesion Mask (Optional):</label>
                <input type="file" onChange={(e) => setExpertMaskFile(e.target.files?.[0] || null)} />
              </div>
              <button className="btn btn-primary" type="submit" disabled={processing}>
                <Activity size={16} />
                {processing ? 'Analyzing MRI Scan...' : 'Upload & Analyze MRI'}
              </button>
            </div>
          </form>
        ) : (
          <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 260 }}>
              <label className="field-label">Select Dataset Case (ISLES 2022)</label>
              <select
                className="select"
                value={selectedDatasetCase}
                onChange={(e) => setSelectedDatasetCase(e.target.value)}
              >
                {datasetCases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_identifier} — {[
                      c.modalities.dwi && 'DWI',
                      c.modalities.adc && 'ADC',
                      c.modalities.flair && 'FLAIR',
                      c.modalities.expert_mask && 'Expert Mask',
                    ]
                      .filter(Boolean)
                      .join(', ')}
                  </option>
                ))}
              </select>
            </div>
            <button
              className="btn btn-primary"
              onClick={handleAnalyzeDatasetCase}
              disabled={!selectedDatasetCase || processing}
            >
              <Activity size={16} />
              {processing ? 'Analyzing...' : 'Load & Analyze Case'}
            </button>
          </div>
        )}
      </div>

      {/* Results Sub-Navigation */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button
            className={`btn ${activeSubPanel === 'imaging' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setActiveSubPanel('imaging')}
          >
            <BarChart3 size={15} /> MRI Findings &amp; 2D/3D Views
          </button>
          <button
            className={`btn ${activeSubPanel === 'clinical' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setActiveSubPanel('clinical')}
          >
            <HeartPulse size={15} /> Clinical Parameters {clinicalResult ? `(${clinicalResult.abnormal_count} flagged)` : ''}
          </button>
          <button
            className={`btn ${activeSubPanel === 'evaluation' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setActiveSubPanel('evaluation')}
          >
            <FileCheck2 size={15} /> Combined Summary &amp; Accuracy
          </button>
        </div>

        {(activeCase || clinicalResult) && (
          <button className="btn btn-secondary" onClick={handleSaveCase}>
            <Save size={15} /> Save Assessment
          </button>
        )}
      </div>

      {/* Sub-panel 1: Plain-English Findings + 2D Viewer + 3D Brain & Lesion + Dataset Comparison */}
      {activeSubPanel === 'imaging' && (
        <div>
          {!activeCase ? (
            <div className="card">
              <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                Upload an MRI scan above or select an ISLES 2022 case to detect ischemic findings, inspect 2D slices, and explore the 3D brain reconstruction.
              </p>
            </div>
          ) : (
            <>
              {/* Plain-English Detected Findings Banner */}
              {interpretation?.findings_summary?.length > 0 && (
                <div className="card" style={{ background: '#eff6ff', borderColor: '#bfdbfe' }}>
                  <h3 className="card-title" style={{ marginBottom: 8 }}>
                    <CheckCircle2 size={18} color="#1565c0" /> Detected MRI Findings — {activeCase.case_label}
                  </h3>
                  <ul style={{ margin: 0, paddingLeft: 20, fontSize: '0.88rem', color: 'var(--blue-900)' }}>
                    {interpretation.findings_summary.map((line, idx) => (
                      <li key={idx} style={{ marginBottom: 4 }}>{line}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Summary Metric Strip */}
              <div className="grid-4" style={{ marginBottom: 16 }}>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Suspected Diffusion Region</div>
                  <div className="metric-value" style={{ fontSize: '1.2rem' }}>
                    {interpretation?.diffusion_observation
                      ? `${interpretation.diffusion_observation.concordant_volume_ml.toFixed(2)} mL`
                      : '—'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {interpretation?.diffusion_observation
                      ? `${interpretation.diffusion_observation.cluster_count} focal region(s)`
                      : 'Upload DWI + ADC for screening'}
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">AI Lesion Volume</div>
                  <div className="metric-value" style={{ fontSize: '1.2rem' }}>
                    {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(2)} mL` : 'Not Run'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {segResult?.ai_volume
                      ? `${segResult.ai_volume.voxel_count.toLocaleString()} voxels (DeepISLES)`
                      : 'Attach DeepISLES mask or connect GPU'}
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Expert Lesion Volume</div>
                  <div className="metric-value" style={{ fontSize: '1.2rem' }}>
                    {activeCase.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(2)} mL` : 'Not Provided'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {activeCase.expert_volume
                      ? `${activeCase.expert_volume.voxel_count.toLocaleString()} voxels`
                      : 'Optional reference mask'}
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Clinical Status</div>
                  <div className="metric-value" style={{ fontSize: '1.2rem' }}>
                    {clinicalResult ? `${clinicalResult.abnormal_count} Flagged` : 'Pending'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {clinicalResult ? `${clinicalResult.normal_count} normal measurements` : 'Enter vitals & labs in Clinical tab'}
                  </div>
                </div>
              </div>

              {/* 2D Multi-Planar MRI Viewer */}
              <MriViewer2D
                activeCase={activeCase}
                segResult={segResult}
                peakSlices={interpretation?.diffusion_observation?.peak_slices}
              />

              {/* 3D Brain & Lesion + Dataset Comparison */}
              <div className="grid-2" style={{ marginTop: 18 }}>
                <LesionViewer3D activeCase={activeCase} segResult={segResult} />

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="card-header">
                    <h2 className="card-title"><Database size={20} /> Dataset Comparison &amp; Mask Import</h2>
                    <span className="badge badge-blue">ISLES 2022</span>
                  </div>

                  {interpretation?.dataset_reference_comparison?.length > 0 && (
                    <table className="table" style={{ marginBottom: 14 }}>
                      <thead>
                        <tr>
                          <th>Reference Case</th>
                          <th>Matrix</th>
                          <th>Spacing Diff</th>
                          <th>Expert Mask</th>
                        </tr>
                      </thead>
                      <tbody>
                        {interpretation.dataset_reference_comparison.map((ref) => (
                          <tr key={ref.case_identifier}>
                            <td><strong>{ref.case_identifier}</strong></td>
                            <td>{ref.dimensions?.join('×') || '—'}</td>
                            <td>{ref.mean_spacing_diff_mm != null ? `${ref.mean_spacing_diff_mm} mm` : '—'}</td>
                            <td>{ref.has_expert_mask ? 'Yes' : 'Sample Only'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  <div style={{ paddingTop: 12, borderTop: '1px solid var(--border)' }}>
                    <h4 style={{ margin: '0 0 6px', color: 'var(--blue-900)', fontSize: '0.92rem' }}>
                      Attach DeepISLES Lesion Mask (Optional)
                    </h4>
                    <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: '0 0 10px' }}>
                      Upload a DeepISLES output mask (<code>lesion_msk.nii.gz</code>) generated via Google Colab or Docker to view exact AI lesion volume and evaluation scores.
                    </p>
                    <form onSubmit={handleImportMask} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                      <input type="file" onChange={(e) => setImportMaskFile(e.target.files?.[0] || null)} style={{ flex: 1 }} />
                      <button className="btn btn-secondary" type="submit" disabled={!importMaskFile || processing}>
                        Attach Mask
                      </button>
                    </form>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Sub-panel 2: Clinical Parameters */}
      {activeSubPanel === 'clinical' && (
        <ClinicalModule
          activeCase={activeCase}
          clinicalResult={clinicalResult}
          onClinicalAnalyzed={onClinicalAnalyzed}
        />
      )}

      {/* Sub-panel 3: Combined Summary & Segmentation Accuracy */}
      {activeSubPanel === 'evaluation' && (
        <div>
          <div className="grid-2" style={{ marginBottom: 16 }}>
            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title" style={{ marginBottom: 10 }}>MRI Scan Results</h3>
              <p style={{ fontSize: '0.86rem', margin: 0 }}>
                <strong>Case:</strong> {activeCase?.case_label || 'None selected'}<br />
                <strong>Suspected Diffusion Volume:</strong>{' '}
                {interpretation?.diffusion_observation
                  ? `${interpretation.diffusion_observation.concordant_volume_ml.toFixed(2)} mL`
                  : '—'}<br />
                <strong>AI Lesion Volume:</strong>{' '}
                {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(3)} mL` : 'Pending DeepISLES mask'}<br />
                <strong>Expert Reference Volume:</strong>{' '}
                {activeCase?.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(3)} mL` : 'Not attached'}
              </p>
            </div>

            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title" style={{ marginBottom: 10 }}>Clinical Parameters Summary</h3>
              {clinicalResult ? (
                <p style={{ fontSize: '0.86rem', margin: 0 }}>
                  <strong>Measurements Checked:</strong> {clinicalResult.abnormal_flags.length}<br />
                  <strong>Normal:</strong> {clinicalResult.normal_count} • <strong>Flagged:</strong>{' '}
                  {clinicalResult.abnormal_count}
                </p>
              ) : (
                <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', margin: 0 }}>
                  No clinical parameters entered yet. Use the Clinical Parameters tab to enter BP, ECG, Glucose, CBC, and Lipids.
                </p>
              )}
            </div>
          </div>

          <EvaluationPanel
            activeCase={activeCase}
            segResult={segResult}
            evalResult={evalResult}
            onEvaluated={onEvaluated}
          />
        </div>
      )}
    </div>
  );
}
