import React, { useEffect, useState } from 'react';
import { BarChart3, CheckSquare, FileText, History, Printer, Save } from 'lucide-react';
import { api } from '../services/api';

export function VolumePanel({ activeCase, segResult }) {
  const expertVol = activeCase?.expert_volume;
  const aiVol = segResult?.ai_volume;

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title"><BarChart3 size={20} /> Stage 5 — Lesion Volume Estimation</h2>
        <span className="badge badge-blue">Voxel Count × Physical Voxel Volume</span>
      </div>
      <div className="grid-2">
        <div className="metric-box">
          <div className="metric-label">AI-Predicted Mask Volume (DeepISLES)</div>
          {aiVol ? (
            <>
              <div className="metric-value">{aiVol.volume_ml.toFixed(4)} mL</div>
              <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 4 }}>
                {aiVol.volume_mm3.toLocaleString()} mm³ • {aiVol.voxel_count.toLocaleString()} voxels • Spacing:{' '}
                {aiVol.voxel_spacing_mm.join(' × ')} mm ({aiVol.lesion_component_count} discrete lesions)
              </div>
            </>
          ) : (
            <p style={{ color: 'var(--text-muted)', margin: '8px 0 0' }}>No AI-predicted mask generated or imported yet.</p>
          )}
        </div>

        <div className="metric-box">
          <div className="metric-label">Expert-Annotated Mask Volume (Reference)</div>
          {expertVol ? (
            <>
              <div className="metric-value">{expertVol.volume_ml.toFixed(4)} mL</div>
              <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 4 }}>
                {expertVol.volume_mm3.toLocaleString()} mm³ • {expertVol.voxel_count.toLocaleString()} voxels • Spacing:{' '}
                {expertVol.voxel_spacing_mm.join(' × ')} mm ({expertVol.lesion_component_count} discrete lesions)
              </div>
            </>
          ) : (
            <p style={{ color: 'var(--text-muted)', margin: '8px 0 0' }}>No expert-annotated mask attached to this case.</p>
          )}
        </div>
      </div>
    </div>
  );
}

export function EvaluationPanel({ activeCase, segResult, evalResult, onEvaluated }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleEvaluate = async () => {
    if (!activeCase) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.computeEvaluation(activeCase.case_id, segResult?.result_id);
      onEvaluated(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title"><CheckSquare size={20} /> Stage 7 — Segmentation Evaluation (AI vs Expert)</h2>
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            Quantitative comparison against expert consensus annotation
          </div>
        </div>
        <button
          className="btn btn-primary"
          onClick={handleEvaluate}
          disabled={!activeCase?.has_expert_mask || !segResult || loading}
        >
          {loading ? 'Computing Metrics...' : 'Compute Evaluation Metrics'}
        </button>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {(!activeCase?.has_expert_mask || !segResult) && (
        <div className="alert-box alert-info">
          Both an <strong>Expert-Annotated Reference Mask</strong> and a genuine <strong>AI-Predicted DeepISLES Mask</strong>{' '}
          are required to compute Dice, Sensitivity, Precision, and Lesion-wise F1.
        </div>
      )}

      {evalResult && (
        <>
          <div className="grid-4" style={{ marginBottom: 14 }}>
            <div className="metric-box">
              <div className="metric-label">Dice Similarity (DSC)</div>
              <div className="metric-value">{(evalResult.dice_similarity * 100).toFixed(2)}%</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">Sensitivity (Recall)</div>
              <div className="metric-value">{(evalResult.sensitivity * 100).toFixed(2)}%</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">Precision (PPV)</div>
              <div className="metric-value">{(evalResult.precision_score * 100).toFixed(2)}%</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">Lesion-wise F1</div>
              <div className="metric-value">{(evalResult.lesion_wise_f1 * 100).toFixed(2)}%</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="metric-box">
              <div className="metric-label">Voxel Confusion</div>
              <div style={{ fontSize: '0.85rem', marginTop: 6 }}>
                TP: {evalResult.voxel_confusion.tp.toLocaleString()} • FP: {evalResult.voxel_confusion.fp.toLocaleString()} • FN:{' '}
                {evalResult.voxel_confusion.fn.toLocaleString()}
              </div>
            </div>
            <div className="metric-box">
              <div className="metric-label">Lesion Component Counts</div>
              <div style={{ fontSize: '0.85rem', marginTop: 6 }}>
                Expert: {evalResult.lesion_counts.expert_lesions} • Predicted: {evalResult.lesion_counts.predicted_lesions} • TP:{' '}
                {evalResult.lesion_counts.tp_lesions} • FP: {evalResult.lesion_counts.fp_lesions} • FN:{' '}
                {evalResult.lesion_counts.fn_lesions}
              </div>
            </div>
          </div>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: 10 }}>
            Case: <strong>{evalResult.case_identifier}</strong> • Method: {evalResult.evaluation_method} •{' '}
            {evalResult.disclaimer}
          </p>
        </>
      )}
    </div>
  );
}

export function IntegratedAndReport({
  mode,
  activeCase,
  segResult,
  clinicalResult,
  evalResult,
  onSaveSuccess,
}) {
  const [analyses, setAnalyses] = useState([]);
  const [saving, setSaving] = useState(false);

  const loadHistory = () => {
    api.listAnalyses().then((res) => setAnalyses(res.analyses || [])).catch(() => {});
  };

  useEffect(() => {
    if (mode === 'history') loadHistory();
  }, [mode]);

  const handleSaveSnapshot = async () => {
    setSaving(true);
    try {
      await api.saveAnalysis({
        title: `Cerebra Analysis — ${activeCase?.case_label || 'Clinical Record'}`,
        case_id: activeCase?.case_id || null,
        case_label: activeCase?.case_label || null,
        result_id: segResult?.result_id || null,
        ai_volume_ml: segResult?.ai_volume?.volume_ml ?? null,
        expert_volume_ml: activeCase?.expert_volume?.volume_ml ?? null,
        clinical_abnormal_count: clinicalResult?.abnormal_count ?? null,
        dice_similarity: evalResult?.dice_similarity ?? null,
      });
      if (onSaveSuccess) onSaveSuccess();
      loadHistory();
    } finally {
      setSaving(false);
    }
  };

  if (mode === 'history') {
    return (
      <div className="card">
        <div className="card-header">
          <h2 className="card-title"><History size={20} /> Saved Analysis History</h2>
          <button className="btn btn-secondary" onClick={loadHistory}>Refresh</button>
        </div>
        {analyses.length === 0 ? (
          <p style={{ color: 'var(--text-secondary)' }}>No saved analysis records yet. Save an integrated summary to record it here.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Case</th>
                <th>AI Vol (mL)</th>
                <th>Expert Vol (mL)</th>
                <th>Dice</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {analyses.map((a) => (
                <tr key={a.id}>
                  <td><strong>{a.title}</strong></td>
                  <td>{a.case_label || '—'}</td>
                  <td>{a.ai_volume_ml != null ? Number(a.ai_volume_ml).toFixed(3) : '—'}</td>
                  <td>{a.expert_volume_ml != null ? Number(a.expert_volume_ml).toFixed(3) : '—'}</td>
                  <td>{a.dice_similarity != null ? `${(a.dice_similarity * 100).toFixed(1)}%` : '—'}</td>
                  <td>{new Date(a.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <FileText size={20} /> {mode === 'report' ? 'MSc Research Report' : 'Integrated MRI & Clinical Analysis Dashboard'}
            </h2>
            <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              MRI-derived neuroimaging biomarkers and clinical parameters are displayed side-by-side and strictly separated by source
            </div>
          </div>
          <div className="no-print" style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-primary" onClick={handleSaveSnapshot} disabled={saving}>
              <Save size={15} /> {saving ? 'Saving...' : 'Save Analysis Record'}
            </button>
            {mode === 'report' && (
              <button className="btn btn-secondary" onClick={() => window.print()}>
                <Printer size={15} /> Print / Save PDF
              </button>
            )}
          </div>
        </div>

        <div className="grid-2">
          <div className="card" style={{ marginBottom: 0 }}>
            <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)' }}>Source A: MRI &amp; Lesion Segmentation</h4>
            <p style={{ fontSize: '0.84rem' }}>
              <strong>Case:</strong> {activeCase?.case_label || 'None selected'}<br />
              <strong>Source Type:</strong> {activeCase?.source_type || '—'}<br />
              <strong>Dimensions:</strong> {activeCase?.spatial_metadata?.dimensions?.join(' × ') || '—'}<br />
              <strong>AI-Predicted Volume:</strong>{' '}
              {segResult?.ai_volume ? `${segResult.ai_volume.volume_ml.toFixed(4)} mL` : 'Pending DeepISLES inference'}<br />
              <strong>Expert Reference Volume:</strong>{' '}
              {activeCase?.expert_volume ? `${activeCase.expert_volume.volume_ml.toFixed(4)} mL` : 'Not provided'}
            </p>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)' }}>Source B: Clinical Parameters (User-Entered)</h4>
            {clinicalResult ? (
              <p style={{ fontSize: '0.84rem' }}>
                <strong>Evaluated Parameters:</strong> {clinicalResult.abnormal_flags.length}<br />
                <strong>Normal:</strong> {clinicalResult.normal_count} • <strong>Abnormal/Borderline:</strong>{' '}
                {clinicalResult.abnormal_count}<br />
                <strong>WHO 2019 CVD Chart Applicable:</strong>{' '}
                {clinicalResult.who_cvd_framework.is_applicable_to_current_record ? 'Primary Prevention Criteria Met' : 'Not Applicable'}<br />
                <strong>Combined Stroke Risk Prediction:</strong> Not computed (requires validated longitudinal outcome model)
              </p>
            ) : (
              <p style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>No clinical parameter record submitted yet.</p>
            )}
          </div>
        </div>
      </div>

      {evalResult && (
        <div className="card">
          <h4 style={{ margin: '0 0 8px', color: 'var(--blue-900)' }}>Segmentation Evaluation Summary</h4>
          <p style={{ fontSize: '0.86rem', margin: 0 }}>
            Dice: <strong>{(evalResult.dice_similarity * 100).toFixed(2)}%</strong> • Sensitivity:{' '}
            <strong>{(evalResult.sensitivity * 100).toFixed(2)}%</strong> • Precision:{' '}
            <strong>{(evalResult.precision_score * 100).toFixed(2)}%</strong> • Lesion-wise F1:{' '}
            <strong>{(evalResult.lesion_wise_f1 * 100).toFixed(2)}%</strong>
          </p>
        </div>
      )}
    </div>
  );
}
