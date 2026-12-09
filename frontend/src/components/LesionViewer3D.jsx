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
  const [maskSource, setMaskSource] = useState(hasAi ? 'ai_predicted' : 'expert_annotated');
  const [meshData, setMeshData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (maskSource === 'ai_predicted' && !hasAi && hasExpert) {
      setMaskSource('expert_annotated');
    } else if (maskSource === 'expert_annotated' && !hasExpert && hasAi) {
      setMaskSource('ai_predicted');
    }
  }, [activeCase?.case_id, segResult?.result_id, hasAi, hasExpert, maskSource]);

  useEffect(() => {
    if (!activeCase) return;
    if (maskSource === 'expert_annotated' && !hasExpert) return;
    if (maskSource === 'ai_predicted' && !hasAi) return;

    setLoading(true);
    setError(null);
    api
      .get3DMesh(activeCase.case_id, maskSource, segResult?.result_id)
      .then((data) => setMeshData(data))
      .catch((err) => setError(err.message || 'Failed to reconstruct 3D lesion mesh.'))
      .finally(() => setLoading(false));
  }, [activeCase?.case_id, maskSource, segResult?.result_id, hasExpert, hasAi]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !meshData) return;

    el.innerHTML = '';
    const width = el.clientWidth || 720;
    const height = 420;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x07111f);

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 2000);
    camera.position.set(85, 65, 95);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controlsRef.current = controls;

    // Scientific grid & axes reference in physical mm
    const grid = new THREE.GridHelper(160, 16, 0x1e40af, 0x1e293b);
    grid.position.y = -45;
    scene.add(grid);

    const axes = new THREE.AxesHelper(35);
    scene.add(axes);

    // Three-point clinical lighting
    scene.add(new THREE.AmbientLight(0xdbeafe, 0.65));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
    keyLight.position.set(100, 120, 80);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0x93c5fd, 0.55);
    fillLight.position.set(-80, -60, -90);
    scene.add(fillLight);

    if (meshData.vertex_count > 0 && meshData.face_count > 0) {
      const geom = new THREE.BufferGeometry();
      geom.setAttribute('position', new THREE.Float32BufferAttribute(meshData.vertices, 3));
      geom.setAttribute('normal', new THREE.Float32BufferAttribute(meshData.normals, 3));
      geom.setIndex(meshData.faces);

      const mat = new THREE.MeshPhysicalMaterial({
        color: maskSource === 'ai_predicted' ? 0xef4444 : 0x10b981,
        roughness: 0.35,
        metalness: 0.05,
        clearcoat: 0.25,
        side: THREE.DoubleSide,
      });
      const lesionMesh = new THREE.Mesh(geom, mat);
      scene.add(lesionMesh);

      // Fit camera distance to lesion bounding radius
      geom.computeBoundingSphere();
      const r = geom.boundingSphere ? Math.max(geom.boundingSphere.radius, 18) : 45;
      camera.position.set(r * 2.2, r * 1.6, r * 2.2);
      controls.target.set(0, 0, 0);
      controls.update();
    }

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
      cameraRef.current.position.set(85, 65, 95);
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  };

  if (!activeCase || (!hasExpert && !hasAi)) {
    return (
      <div className="card">
        <h2 className="card-title"><Box size={20} /> 3D Lesion Reconstruction (Three.js)</h2>
        <p style={{ color: 'var(--text-secondary)' }}>
          A segmentation mask (AI-predicted via DeepISLES or Expert-annotated from ISLES 2022 / upload) is
          required to generate a patient-specific 3D Marching Cubes lesion surface mesh. Cerebra never
          displays decorative placeholder brain models as lesion reconstructions.
        </p>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title"><Box size={20} /> 3D Lesion Surface Reconstruction (Three.js)</h2>
          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            True Marching Cubes isosurface extracted from binary NIfTI mask in physical mm space
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button
            className={`btn ${maskSource === 'ai_predicted' ? 'btn-primary' : 'btn-secondary'}`}
            disabled={!hasAi}
            onClick={() => setMaskSource('ai_predicted')}
          >
            AI-Predicted Mask
          </button>
          <button
            className={`btn ${maskSource === 'expert_annotated' ? 'btn-primary' : 'btn-secondary'}`}
            disabled={!hasExpert}
            onClick={() => setMaskSource('expert_annotated')}
          >
            Expert-Annotated Mask
          </button>
          <button className="btn btn-secondary" onClick={handleResetView}>
            <RotateCcw size={15} /> Reset View
          </button>
        </div>
      </div>

      {error && <div className="alert-box alert-error">{error}</div>}
      {loading && <div className="alert-box alert-info">Reconstructing 3D lesion geometry...</div>}

      <div
        ref={containerRef}
        style={{
          width: '100%',
          height: 420,
          borderRadius: 10,
          overflow: 'hidden',
          border: '1px solid #1e293b',
          background: '#07111f',
        }}
      />

      {meshData && (
        <div className="grid-4" style={{ marginTop: 14 }}>
          <div className="metric-box">
            <div className="metric-label">Lesion Volume</div>
            <div className="metric-value">{meshData.volume.volume_ml.toFixed(3)} mL</div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {meshData.volume.volume_mm3.toLocaleString()} mm³
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">Segmented Voxels</div>
            <div className="metric-value">{meshData.volume.voxel_count.toLocaleString()}</div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              Components: {meshData.volume.lesion_component_count}
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">Voxel Spacing</div>
            <div className="metric-value" style={{ fontSize: '1.1rem' }}>
              {meshData.volume.voxel_spacing_mm.join(' × ')} mm
            </div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {meshData.volume.voxel_volume_mm3} mm³/voxel
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">3D Mesh Topology</div>
            <div className="metric-value" style={{ fontSize: '1.1rem' }}>
              {meshData.vertex_count.toLocaleString()} verts
            </div>
            <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              {meshData.face_count.toLocaleString()} triangles ({meshData.mask_source})
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
