import * as THREE from 'three';
import { REL } from '../physics/relativity.js';

// temporary harness: static observer controllable from the console
export function startGame(engine, params) {
  const pos = new THREE.Vector3(-70, 1.65, 0), vel = new THREE.Vector3(), quat = new THREE.Quaternion();
  const eul = new THREE.Euler(0, -Math.PI / 2, 0, 'YXZ');
  const api = window.__lc;
  api.set = (x, y, z, yaw, pitch, bx = 0, by = 0, bz = 0) => {
    pos.set(x, y, z); eul.set(pitch, yaw, 0, 'YXZ'); vel.set(bx, by, bz).multiplyScalar(REL.c);
  };
  api.frame = (n = 1) => { for (let i = 0; i < n; i++) { quat.setFromEuler(eul); engine.setObserver(pos, vel, quat); engine.render(1 / 60); } };
  window.addEventListener('resize', () => engine.resize());
  api.frame(2);
}
