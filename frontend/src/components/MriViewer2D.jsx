import React, { useEffect, useState } from 'react';
import { Eye, Layers, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { api } from '../services/api';

const PLANES = ['axial', 'coronal', 'sagittal'];

function SlicePanel({
  caseId,
  modality,
  plane,
  resultId,
  initialSlice,
  showExpert,
  showAi,
  showDiffusionPreview,
  opacity,
  hasExpert,
  hasAi,
}) {
  const [sliceIdx, setSliceIdx] = useState(0);
  const [maxIdx, setMaxIdx] = useState(0);
  const [imgB64, setImgB64] = useState('');
  const [meta, setMeta] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragStart, setDragStart] = useState(null);
  const [initialized, setInitialized] = useState(false);

  useEffect(() => {
    setInitialized(false);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    if (typeof initialSlice === 'number' && initialSlice >= 0) {
      setSliceIdx(initialSlice);
    }
  }, [caseId, modality, plane, initialSlice]);

  useEffect(() => {
    if (!caseId) return;
    let cancelled = false;
    api
      .getSlice({
        case_id: caseId,
        modality,
        plane,
        slice_index: sliceIdx,
        result_id: resultId || '',
        show_expert: showExpert && hasExpert,
        show_ai: showAi && hasAi,
        show_diffusion_preview: showDiffusionPreview,
        overlay_opacity: opacity,
      })
      .then((res) => {
        if (cancelled) return;
        setImgB64(res.image_base64_png);
        setMaxIdx(res.max_slice_index);
        setMeta(res);
        if (!initialized && res.max_slice_index > 0) {
          setInitialized(true);
          if (typeof initialSlice === 'number' && initialSlice <= res.max_slice_index) {
            setSliceIdx(initialSlice);
          } else {
            setSliceIdx(Math.floor(res.max_slice_index / 2));
          }
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [
    caseId,
    modality,
    plane,
    sliceIdx,
    resultId,
    showExpert,
    showAi,
    showDiffusionPreview,
    opacity,
    hasExpert,
    hasAi,
    initialized,
    initialSlice,
  ]);

  const handleMouseDown = (e) => setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
  const handleMouseMove = (e) => {
    if (!dragStart) return;
    setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
  };
  const handleMouseUp = () => setDragStart(null);

  return (
    <div className="card" style={{ marginBottom: 0, padding: 14 }}>
      <div className="card-header" style={{ marginBottom: 8 }}>
        <span style={{ fontWeight: 700, textTransform: 'capitalize', color: 'var(--blue-900)' }}>
          {plane} View ({modality.toUpperCase()})
        </span>
        <div style={{ display: 'flex', gap: 4 }}>
          <button className="btn btn-secondary" style={{ padding: '4px 8px' }} onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))} title="Zoom In">
            <ZoomIn size={14} />
          </button>
          <button className="btn btn-secondary" style={{ padding: '4px 8px' }} onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))} title="Zoom Out">
            <ZoomOut size={14} />
          </button>
          <button className="btn btn-secondary" style={{ padding: '4px 8px' }} onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }} title="Reset">
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      <div
        className="mri-viewport"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        {imgB64 ? (
          <img
            src={`data:image/png;base64,${imgB64}`}
            alt={`${modality} ${plane} slice ${sliceIdx}`}
            draggable={false}
            style={{
              maxWidth: '100%',
              maxHeight: 290,
              objectFit: 'contain',
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transition: dragStart ? 'none' : 'transform 0.08s ease-out',
              userSelect: 'none',
            }}
          />
        ) : (
          <span style={{ color: '#94a3b8', fontSize: '0.85rem' }}>Loading slice...</span>
        )}
      </div>

      <div style={{ marginTop: 10 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
          <span>Slice {sliceIdx} / {maxIdx}</span>
          <span>Zoom: {zoom}x</span>
        </div>
        <input
          type="range"
          min={0}
          max={Math.max(maxIdx, 0)}
          value={sliceIdx}
          onChange={(e) => setSliceIdx(Number(e.target.value))}
          style={{ width: '100%' }}
        />
        {meta && (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 4 }}>
            {showDiffusionPreview && meta.diffusion_preview_pixels_on_slice > 0 && (
              <span className="badge badge-amber">Highlighted region: {meta.diffusion_preview_pixels_on_slice} px</span>
            )}
            {hasExpert && showExpert && meta.expert_mask_pixels_on_slice > 0 && (
              <span className="badge badge-green">Expert: {meta.expert_mask_pixels_on_slice} px</span>
            )}
            {hasAi && showAi && meta.ai_mask_pixels_on_slice > 0 && (
              <span className="badge badge-red">AI Lesion: {meta.ai_mask_pixels_on_slice} px</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default function MriViewer2D({ activeCase, segResult, peakSlices }) {
  const availableModalities = [
    activeCase?.has_dwi ? 'dwi' : null,
    activeCase?.has_adc ? 'adc' : null,
    activeCase?.has_flair ? 'flair' : null,
  ].filter(Boolean);

  const [modality, setModality] = useState(availableModalities[0] || 'dwi');
  const [showExpert, setShowExpert] = useState(true);
  const [showAi, setShowAi] = useState(true);
  const [showDiffusionPreview, setShowDiffusionPreview] = useState(true);
  const [opacity, setOpacity] = useState(0.5);

  useEffect(() => {
    if (availableModalities.length > 0 && !availableModalities.includes(modality)) {
      setModality(availableModalities[0]);
    }
  }, [activeCase?.case_id]);

  if (!activeCase) {
    return (
      <div className="card">
        <h2 className="card-title"><Eye size={20} /> 2D MRI Slice Viewer</h2>
        <p style={{ color: 'var(--text-secondary)' }}>Upload or load an MRI scan to inspect Axial, Coronal, and Sagittal views.</p>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title"><Layers size={20} /> Interactive 2D MRI Viewer</h2>
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: 2 }}>
            {activeCase.case_label} • Voxel Size: {activeCase.spatial_metadata?.voxel_spacing_mm?.join(' × ')} mm
          </div>
        </div>

        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', gap: 6 }}>
            {availableModalities.map((m) => (
              <button
                key={m}
                className={`btn ${modality === m ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setModality(m)}
              >
                {m.toUpperCase()}
              </button>
            ))}
          </div>

          {activeCase.has_dwi && (
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: '0.83rem' }}>
              <input
                type="checkbox"
                checked={showDiffusionPreview}
                onChange={(e) => setShowDiffusionPreview(e.target.checked)}
              />
              <span className="badge badge-amber">Suspected Region</span>
            </label>
          )}

          {activeCase.has_expert_mask && (
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: '0.83rem' }}>
              <input
                type="checkbox"
                checked={showExpert}
                onChange={(e) => setShowExpert(e.target.checked)}
              />
              <span className="badge badge-green">Expert Mask</span>
            </label>
          )}

          {segResult && (
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: '0.83rem' }}>
              <input
                type="checkbox"
                checked={showAi}
                onChange={(e) => setShowAi(e.target.checked)}
              />
              <span className="badge badge-red">AI Lesion Mask</span>
            </label>
          )}

          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: '0.82rem' }}>
            <span>Opacity:</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={opacity}
              onChange={(e) => setOpacity(Number(e.target.value))}
              style={{ width: 80 }}
            />
          </div>
        </div>
      </div>

      <div className="grid-3">
        {PLANES.map((plane) => (
          <SlicePanel
            key={plane}
            caseId={activeCase.case_id}
            modality={modality}
            plane={plane}
            resultId={segResult?.result_id}
            initialSlice={peakSlices?.[plane]}
            showExpert={showExpert}
            showAi={showAi}
            showDiffusionPreview={showDiffusionPreview}
            opacity={opacity}
            hasExpert={Boolean(activeCase.has_expert_mask)}
            hasAi={Boolean(segResult)}
          />
        ))}
      </div>
    </div>
  );
}
