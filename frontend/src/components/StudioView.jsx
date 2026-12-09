import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Cpu,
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
  const [inputMode, setInputMode] = useState('upload'); // 'upload' | 'dataset'
  const [caseLabel, setCaseLabel] = useState('');
  const [dwiFile, setDwiFile] = useState(null);
  const [adcFile, setAdcFile] = useState(null);
  const [flairFile, setFlairFile] = useState(null);
  const [expertMaskFile, setExpertMaskFile] = useState(null);

  const [datasetCases, setDatasetCases] = useState([]);
  const [selectedDatasetCase, setSelectedDatasetCase] = useState('');
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState(null);
  const [deepislesNote, setDeepislesNote] = useState(null);
  const [importMaskFile, setImportMaskFile] = useState(null);
  const [activeSubPanel, setActiveSubPanel] = useState('imaging'); // 'imaging' | 'clinical' | 'evaluation'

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

    // Automatically attempt DeepISLES inference if local GPU or remote Colab worker is active
    try {
      const seg = await api.segmentCase(loadedCase.case_id, { skullStrip: false, fast: false });
      onSegmented(seg.result);
      setDeepislesNote(null);

      // If expert mask also exists, auto-compute evaluation metrics immediately
      if (loadedCase.has_expert_mask) {
        const ev = await api.computeEvaluation(loadedCase.case_id, seg.result.result_id);
        onEvaluated(ev);
      }
    } catch (segErr) {
      if (segErr.status === 503) {
        setDeepislesNote(
          'MRI preprocessed and interpreted against ISLES 2022. DeepISLES neural inference requires a CUDA/Colab GPU worker (or you can attach a DeepISLES lesion_msk.nii.gz below).'
        );
      } else {
        setDeepislesNote(segErr.message);
      }
    }
  };

  const handleAnalyzeUpload = async (e) => {
    e.preventDefault();
    if (!dwiFile) {
      setError('Please select at least a DWI MRI file (.nii, .nii.gz, or .mha).');
      return;
    }
    setProcessing(true);
    setError(null);
    setDeepislesNote(null);
    try {
      const fd = new FormData();
      fd.append('case_label', caseLabel || dwiFile.name.replace(/\.(nii\.gz|nii|mha)$/i, ''));
      fd.append('dwi', dwiFile);
      if (adcFile) fd.append('adc', adcFile);
      if (flairFile) fd.append('flair', flairFile);
      if (expertMaskFile) fd.append('expert_mask', expertMaskFile);

      const res = await api.uploadMriCase(fd);
      onCaseReady(res.case);
      await runFullInterpretation(res.case);
      onNotify(`Analyzed MRI scan: ${res.case.case_label}`);
    } catch (err) {
      setError(err.message || 'MRI analysis failed.');
    } finally {
      setProcessing(false);
    }
  };

  const handleAnalyzeDatasetCase = async () => {
    if (!selectedDatasetCase) return;
    setProcessing(true);
    setError(null);
    setDeepislesNote(null);
    try {
      const res = await api.activateDatasetCase(selectedDatasetCase);
      onCaseReady(res.case);
      await runFullInterpretation(res.case);
      onNotify(`Loaded & interpreted dataset case: ${res.case.case_label}`);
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
      setDeepislesNote(null);
      setImportMaskFile(null);
      if (activeCase.has_expert_mask) {
        const ev = await api.computeEvaluation(activeCase.case_id, res.result.result_id);
        onEvaluated(ev);
      }
      onNotify('DeepISLES prediction mask loaded and evaluated.');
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
      {/* Unified Input Bar: MRI Upload / ISLES 2022 + Quick Clinical Toggle */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title"><Sparkles size={20} /> Stroke MRI &amp; Clinical Assessment Studio</h2>
            <div style={{ fontSize: '0.83rem', color: 'var(--text-secondary)' }}>
              Upload a brain MRI scan (DWI, ADC, FLAIR) or pick an ISLES 2022 case to run preprocessing,
              dataset comparison, 2D/3D lesion analysis, and clinical parameter evaluation.
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8 }}>
            <button
              className={`btn ${inputMode === 'upload' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setInputMode('upload')}
            >
              <Upload size={15} /> Upload MRI Scan
            </button>
            <button
              className={`btn ${inputMode === 'dataset' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setInputMode('dataset')}
            >
              <Database size={15} /> Pick ISLES 2022 Case
            </button>
          </div>
        </div>

        {error && <div className="alert-box alert-error">{error}</div>}

        {inputMode === 'upload' ? (
          <form onSubmit={handleAnalyzeUpload} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="grid-4">
              <div>
                <label className="field-label">Case Label</label>
                <input
                  className="input"
                  type="text"
                  value={caseLabel}
                  onChange={(e) => setCaseLabel(e.target.value)}
                  placeholder="e.g. Patient-Stroke-01"
                />
              </div>
              <div>
                <label className="field-label">DWI Scan (.nii / .nii.gz / .mha) *</label>
                <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setDwiFile(e.target.files?.[0] || null)} required />
              </div>
              <div>
                <label className="field-label">ADC Map (Recommended)</label>
                <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setAdcFile(e.target.files?.[0] || null)} />
              </div>
              <div>
                <label className="field-label">FLAIR Scan (Optional)</label>
                <input className="input" type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setFlairFile(e.target.files?.[0] || null)} />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <label className="field-label" style={{ margin: 0 }}>Expert Reference Mask (Optional):</label>
                <input type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setExpertMaskFile(e.target.files?.[0] || null)} />
              </div>
              <button className="btn btn-primary" type="submit" disabled={processing}>
                <Activity size={16} />
                {processing ? 'Processing MRI & Interpreting...' : 'Analyze MRI & Interpret with Dataset'}
              </button>
            </div>
          </form>
        ) : (
          <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 260 }}>
              <label className="field-label">Select Indexed Case (ISLES 2022 / Bundled Sample)</label>
              <select
                className="select"
                value={selectedDatasetCase}
                onChange={(e) => setSelectedDatasetCase(e.target.value)}
              >
                {datasetCases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_identifier} ({c.dataset_id}) — {[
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
              {processing ? 'Loading & Interpreting...' : 'Load & Interpret Case'}
            </button>
          </div>
        )}
      </div>

      {/* Results Navigation Pills (Imaging + Dataset | Clinical Parameters | Evaluation & Save) */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button
            className={`btn ${activeSubPanel === 'imaging' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setActiveSubPanel('imaging')}
          >
            <BarChart3 size={15} /> MRI Output &amp; 2D/3D Results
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
            <FileCheck2 size={15} /> Integrated Summary &amp; Evaluation
          </button>
        </div>

        {(activeCase || clinicalResult) && (
          <button className="btn btn-secondary" onClick={handleSaveCase}>
            <Save size={15} /> Save Assessment
          </button>
        )}
      </div>

      {/* Sub-panel 1: Immediate MRI Results, 2D Viewer, 3D Reconstruction, Dataset Comparison */}
      {activeSubPanel === 'imaging' && (
        <div>
          {!activeCase ? (
            <div className="card">
              <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
                Upload your brain MRI files above or load the bundled ISLES&apos;22 case to view multi-planar slices,
                diffusion interpretation, ISLES 2022 cohort geometry matching, and 3D lesion reconstruction.
              </p>
            </div>
          ) : (
            <>
              {/* Key Output Summary Cards */}
              <div className="grid-4" style={{ marginBottom: 16 }}>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Active MRI Case</div>
                  <div className="metric-value" style={{ fontSize: '1.1rem' }}>{activeCase.case_label}</div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    Grid: {activeCase.spatial_metadata?.dimensions?.join(' × ')} • {activeCase.spatial_metadata?.voxel_spacing_mm?.join(' × ')} mm
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Diffusion Concordance (DWI/ADC)</div>
                  <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                    {interpretation?.diffusion_observation
                      ? `${interpretation.diffusion_observation.concordant_volume_ml.toFixed(2)} mL`
                      : 'DWI + ADC needed'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {interpretation?.diffusion_observation
                      ? `${interpretation.diffusion_observation.concordant_hyper_dwi_hypo_adc_voxels.toLocaleString()} hyper-DWI / hypo-ADC voxels`
                      : 'Descriptive quantile observation'}
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">AI Lesion Volume (DeepISLES)</div>
                  <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                    {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(3)} mL` : 'Awaiting GPU / Mask'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {segResult?.ai_volume
                      ? `${segResult.ai_volume.voxel_count.toLocaleString()} voxels (${segResult.execution_mode})`
                      : 'Connect Colab GPU or import mask below'}
                  </div>
                </div>

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="metric-label">Expert Reference Volume</div>
                  <div className="metric-value" style={{ fontSize: '1.15rem' }}>
                    {activeCase.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(3)} mL` : 'Not Attached'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {activeCase.expert_volume
                      ? `${activeCase.expert_volume.voxel_count.toLocaleString()} voxels`
                      : 'Attach ground-truth mask for evaluation'}
                  </div>
                </div>
              </div>

              {deepislesNote && (
                <div className="card" style={{ background: 'var(--blue-50)', borderColor: 'var(--blue-100)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                    <div style={{ fontSize: '0.86rem', color: 'var(--blue-900)', flex: 1 }}>
                      <strong><Cpu size={15} style={{ verticalAlign: 'text-bottom' }} /> DeepISLES Segmentation Mask:</strong>{' '}
                      {deepislesNote}
                    </div>
                    <form onSubmit={handleImportMask} style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                      <input type="file" accept=".nii,.nii.gz,.gz,.mha" onChange={(e) => setImportMaskFile(e.target.files?.[0] || null)} />
                      <button className="btn btn-primary" type="submit" disabled={!importMaskFile || processing}>
                        Load DeepISLES Mask
                      </button>
                    </form>
                  </div>
                </div>
              )}

              {/* 2D Multi-Planar Viewer */}
              <MriViewer2D activeCase={activeCase} segResult={segResult} />

              {/* 3D Lesion Reconstruction + ISLES 2022 Dataset Interpretation */}
              <div className="grid-2" style={{ marginTop: 18 }}>
                <LesionViewer3D activeCase={activeCase} segResult={segResult} />

                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="card-header">
                    <h2 className="card-title"><Database size={20} /> ISLES 2022 Dataset Interpretation</h2>
                    <span className="badge badge-blue">Quantitative Comparison</span>
                  </div>

                  {interpretation?.modality_profiles && (
                    <table className="table" style={{ marginBottom: 14 }}>
                      <thead>
                        <tr>
                          <th>Modality</th>
                          <th>Matrix</th>
                          <th>Spacing (mm)</th>
                          <th>Median</th>
                          <th>P99</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(interpretation.modality_profiles).map(([mod, p]) => (
                          <tr key={mod}>
                            <td><strong>{mod.toUpperCase()}</strong></td>
                            <td>{p.dimensions.join('×')}</td>
                            <td>{p.voxel_spacing_mm.join('×')}</td>
                            <td>{p.median}</td>
                            <td>{p.p99}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  {interpretation?.dataset_reference_comparison?.length > 0 && (
                    <>
                      <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)', fontSize: '0.9rem' }}>
                        Comparison with Indexed ISLES 2022 Cohort
                      </h4>
                      <table className="table">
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
                              <td>{ref.has_expert_mask ? 'Available' : 'Sample Only'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Sub-panel 2: Clinical Parameter Entry & Analysis */}
      {activeSubPanel === 'clinical' && (
        <ClinicalModule
          activeCase={activeCase}
          clinicalResult={clinicalResult}
          onClinicalAnalyzed={onClinicalAnalyzed}
        />
      )}

      {/* Sub-panel 3: Integrated MRI + Clinical Summary + Segmentation Evaluation */}
      {activeSubPanel === 'evaluation' && (
        <div>
          <div className="grid-2" style={{ marginBottom: 16 }}>
            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title" style={{ marginBottom: 10 }}>MRI &amp; Lesion Biomarkers</h3>
              <p style={{ fontSize: '0.86rem', margin: 0 }}>
                <strong>Case:</strong> {activeCase?.case_label || 'None selected'}<br />
                <strong>AI-Predicted Volume:</strong>{' '}
                {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(4)} mL` : 'Not available yet'}<br />
                <strong>Expert Reference Volume:</strong>{' '}
                {activeCase?.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(4)} mL` : 'Not attached'}<br />
                <strong>DWI/ADC Concordant Volume:</strong>{' '}
                {interpretation?.diffusion_observation
                  ? `${interpretation.diffusion_observation.concordant_volume_ml.toFixed(4)} mL`
                  : '—'}
              </p>
            </div>

            <div className="card" style={{ marginBottom: 0 }}>
              <h3 className="card-title" style={{ marginBottom: 10 }}>Clinical Parameter Summary (Separated Source)</h3>
              {clinicalResult ? (
                <p style={{ fontSize: '0.86rem', margin: 0 }}>
                  <strong>Parameters Evaluated:</strong> {clinicalResult.abnormal_flags.length}<br />
                  <strong>Normal:</strong> {clinicalResult.normal_count} • <strong>Flagged:</strong>{' '}
                  {clinicalResult.abnormal_count}<br />
                  <strong>WHO 2019 CVD Chart Applicable:</strong>{' '}
                  {clinicalResult.who_cvd_framework.is_applicable_to_current_record
                    ? 'Primary prevention criteria met (no risk score fabricated)'
                    : 'Not applicable (acute/prior stroke or missing criteria)'}
                </p>
              ) : (
                <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', margin: 0 }}>
                  No clinical parameters submitted yet. Switch to the Clinical Parameters tab to enter BP, ECG,
                  Glucose, CBC, and Lipids.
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
