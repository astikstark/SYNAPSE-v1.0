import { useEffect, useRef } from 'react';
import * as THREE from 'three';

interface OrbitalEmblemProps {
  size?: number;
  active?: boolean;
  alert?: boolean;
}

export function OrbitalEmblem({ size = 34, active = false, alert = false }: OrbitalEmblemProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer | null = null;
    let rafId = 0;

    try {
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
      camera.position.z = 3.2;

      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
      renderer.setSize(size, size);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      container.innerHTML = '';
      container.appendChild(renderer.domElement);

      const accentColor = alert ? 0xff455c : active ? 0x00e5a8 : 0x00d9ff;

      const coreGeo = new THREE.IcosahedronGeometry(0.68, 0);
      const coreMat = new THREE.MeshBasicMaterial({ color: accentColor, wireframe: true });
      const core = new THREE.Mesh(coreGeo, coreMat);
      scene.add(core);

      const ringGeo = new THREE.TorusGeometry(1.05, 0.045, 8, 36);
      const ringMat = new THREE.MeshBasicMaterial({ color: 0x168bff });
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.rotation.x = Math.PI / 3;
      scene.add(ring);

      const animate = () => {
        rafId = requestAnimationFrame(animate);
        const speed = active ? 0.028 : 0.01;
        core.rotation.y += speed;
        core.rotation.x += speed * 0.6;
        ring.rotation.z -= speed * 1.4;
        renderer?.render(scene, camera);
      };
      animate();
    } catch {
      // Fallback SVG rendered cleanly below when WebGL context isn't present (e.g., jsdom tests)
      container.innerHTML = '';
    }

    return () => {
      cancelAnimationFrame(rafId);
      if (renderer) {
        renderer.dispose();
      }
    };
  }, [size, active, alert]);

  return (
    <div
      style={{ width: size, height: size }}
      className="relative flex items-center justify-center shrink-0"
      aria-label="SYNAPSE Neural Orbital Emblem"
    >
      <div ref={mountRef} className="absolute inset-0 flex items-center justify-center" />
      <svg
        viewBox="0 0 40 40"
        className="w-full h-full pointer-events-none opacity-60"
        fill="none"
      >
        <circle cx="20" cy="20" r="16" stroke={alert ? '#FF455C' : '#00D9FF'} strokeWidth="1" strokeDasharray="4 3" />
        <polygon points="20,7 31,14 31,26 20,33 9,26 9,14" stroke="#168BFF" strokeWidth="1.1" />
        <circle cx="20" cy="20" r="3" fill={alert ? '#FF455C' : '#00D9FF'} />
      </svg>
    </div>
  );
}
