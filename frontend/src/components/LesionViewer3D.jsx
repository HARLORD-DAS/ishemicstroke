import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Box, RotateCcw } from 'lucide-react';
import { api } from '../services/api';

export default function LesionViewer3D({ activeCase, segResult }) {
  const containerRef = useRef(null);
  const controlsRef = useRef(null);
  const cameraRef = useRef(null);

  const hasExpert = Boolean(activeCase?.has_expert_mask);
  const hasAi = Boolean(segResult?.result_id);
  const defaultSource = hasAi ? 'ai_predicted' : hasExpert ? 'expert_annotated' : 'dwi_adc_preview';
  const [maskSource, setMaskSource] = useState(defaultSource);
  const [meshData, setMeshData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setMaskSource(hasAi ? 'ai_predicted' : hasExpert ? 'expert_annotated' : 'dwi_adc_preview');
  }, [activeCase?.case_id, segResult?.result_id, hasAi, hasExpert]);

  useEffect(() => {
    if (!activeCase) return;
    if (maskSource === 'expert_annotated' && !hasExpert) return;
    if (maskSource === 'ai_predicted' && !hasAi) return;

    setLoading(true);
    setError(null);
    api
      .get3DMesh(activeCase.case_id, maskSource, segResult?.result_id)
      .then((data) => setMeshData(data))
      .catch((err) => setError(err.message || 'Unable to generate 3D reconstruction for this scan.'))
      .finally(() => setLoading(false));
  }, [activeCase?.case_id, maskSource, segResult?.result_id, hasExpert, hasAi]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !meshData) return;

    el.innerHTML = '';
    const width = el.clientWidth || 720;
    const height = 400;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x07111f);

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 2000);
    camera.position.set(120, 90, 130);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controlsRef.current = controls;

    scene.add(new THREE.AmbientLight(0xdbeafe, 0.7));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
    keyLight.position.set(120, 140, 100);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0x93c5fd, 0.55);
    fillLight.position.set(-100, -70, -100);
    scene.add(fillLight);

    const group = new THREE.Group();

    // Outer patient brain envelope (translucent blue) when available
    if (meshData.brain_vertices?.length > 0 && meshData.brain_faces?.length > 0) {
      const bGeom = new THREE.BufferGeometry();
      bGeom.setAttribute('position', new THREE.Float32BufferAttribute(meshData.brain_vertices, 3));
      bGeom.setAttribute('normal', new THREE.Float32BufferAttribute(meshData.brain_normals, 3));
      bGeom.setIndex(meshData.brain_faces);
      const bMat = new THREE.MeshPhysicalMaterial({
        color: 0x60a5fa,
        transparent: true,
        opacity: 0.16,
        roughness: 0.5,
        depthWrite: false,
        side: THREE.DoubleSide,
      });
      group.add(new THREE.Mesh(bGeom, bMat));
    }

    // Highlighted lesion / suspected diffusion-restricted region
    if (meshData.vertex_count > 0 && meshData.face_count > 0) {
      const geom = new THREE.BufferGeometry();
      geom.setAttribute('position', new THREE.Float32BufferAttribute(meshData.vertices, 3));
      geom.setAttribute('normal', new THREE.Float32BufferAttribute(meshData.normals, 3));
      geom.setIndex(meshData.faces);

      const lesionColor =
        maskSource === 'ai_predicted'
          ? 0xef4444
          : maskSource === 'expert_annotated'
          ? 0x10b981
          : 0xf59e0b;

      const mat = new THREE.MeshPhysicalMaterial({
        color: lesionColor,
        roughness: 0.32,
        metalness: 0.05,
        clearcoat: 0.25,
        side: THREE.DoubleSide,
      });
      group.add(new THREE.Mesh(geom, mat));
    }

    scene.add(group);

    const box = new THREE.Box3().setFromObject(group);
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const radius = Math.max(sphere.radius || 50, 25);
    camera.position.set(radius * 1.9, radius * 1.2, radius * 1.9);
    controls.target.set(0, 0, 0);
    controls.update();

    let animId = 0;
    const animate = () => {
      animId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const handleResize = () => {
      if (!el) return;
      const w = el.clientWidth || 720;
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      renderer.setSize(w, height);
    };
    window.addEventListener('resize', handleResize);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('resize', handleResize);
      controls.dispose();
      renderer.dispose();
    };
  }, [meshData, maskSource]);

  const handleResetView = () => {
    if (cameraRef.current && controlsRef.current) {
      cameraRef.current.position.set(140, 100, 140);
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  };

  if (!activeCase) return null;

  const sourceTitle =
    maskSource === 'ai_predicted'
      ? 'AI-Detected Lesion (DeepISLES)'
      : maskSource === 'expert_annotated'
      ? 'Expert Reference Lesion'
      : '3D Brain & Highlighted Diffusion Region';

  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div className="card-header">
        <div>
          <h2 className="card-title"><Box size={20} /> 3D Brain &amp; Lesion View</h2>
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            {sourceTitle} • Drag to rotate, scroll to zoom
          </div>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {hasAi && (
            <button
              className={`btn ${maskSource === 'ai_predicted' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setMaskSource('ai_predicted')}
            >
              AI Lesion
            </button>
          )}
          {hasExpert && (
            <button
              className={`btn ${maskSource === 'expert_annotated' ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setMaskSource('expert_annotated')}
            >
              Expert Mask
            </button>
          )}
          <button
            className={`btn ${maskSource === 'dwi_adc_preview' ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setMaskSource('dwi_adc_preview')}
          >
            DWI/ADC Region
          </button>
          <button className="btn btn-secondary" onClick={handleResetView}>
            <RotateCcw size={15} /> Reset
          </button>
        </div>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {loading && <div className="alert-box alert-info">Building 3D brain &amp; lesion surface...</div>}

      <div
        ref={containerRef}
        style={{
          width: '100%',
          height: 400,
          borderRadius: 10,
          overflow: 'hidden',
          border: '1px solid #1e293b',
          background: '#07111f',
        }}
      />

      {meshData && (
        <div className="grid-3" style={{ marginTop: 12 }}>
          <div className="metric-box">
            <div className="metric-label">Highlighted Volume</div>
            <div className="metric-value" style={{ fontSize: '1.2rem' }}>{meshData.volume.volume_ml.toFixed(2)} mL</div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {meshData.volume.volume_mm3.toLocaleString()} mm³
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">Affected Regions</div>
            <div className="metric-value" style={{ fontSize: '1.2rem' }}>{meshData.volume.lesion_component_count}</div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {meshData.volume.voxel_count.toLocaleString()} voxels
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">Voxel Resolution</div>
            <div className="metric-value" style={{ fontSize: '1.05rem' }}>
              {meshData.volume.voxel_spacing_mm.join(' × ')} mm
            </div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {maskSource === 'dwi_adc_preview' ? 'Diffusion Screening' : maskSource === 'ai_predicted' ? 'AI Segmentation' : 'Expert Annotation'}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
