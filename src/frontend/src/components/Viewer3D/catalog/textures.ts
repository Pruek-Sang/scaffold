import * as THREE from "three";

// Repeatable pseudo-random numbers, so every visit and every evidence run paints the same house.
export function seeded(seed: number) {
  let state = seed >>> 0 || 1;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

type RGB = [number, number, number];

/** Tiling value noise on an nx by ny lattice. */
function lattice(nx: number, ny: number, seed: number) {
  const random = seeded(seed);
  const grid = Array.from({ length: nx * ny }, random);
  const at = (i: number, j: number) =>
    grid[(((j % ny) + ny) % ny) * nx + (((i % nx) + nx) % nx)]!;
  return (u: number, v: number) => {
    const x = u * nx,
      y = v * ny;
    const i = Math.floor(x),
      j = Math.floor(y);
    const s = x - i,
      t = y - j;
    const a = s * s * (3 - 2 * s),
      b = t * t * (3 - 2 * t);
    return (
      (at(i, j) * (1 - a) + at(i + 1, j) * a) * (1 - b) +
      (at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a) * b
    );
  };
}

function paint(
  size: number,
  metres: [number, number],
  pixel: (u: number, v: number) => RGB,
) {
  const data = new Uint8Array(size * size * 4);
  for (let j = 0; j < size; j += 1)
    for (let i = 0; i < size; i += 1) {
      const rgb = pixel(i / size, j / size);
      const at = (j * size + i) * 4;
      for (let k = 0; k < 3; k += 1)
        data[at + k] = Math.max(0, Math.min(255, Math.round(rgb[k]! * 255)));
      data[at + 3] = 255;
    }
  const map = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(1 / metres[0], 1 / metres[1]);
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.anisotropy = 4;
  map.colorSpace = THREE.SRGBColorSpace;
  map.needsUpdate = true;
  return map;
}

const grey = (value: number): RGB => [value, value, value];

/** Long fibres along V. The material colour supplies the species. */
export function woodGrain() {
  const broad = lattice(9, 3, 11),
    fine = lattice(90, 5, 12),
    pore = lattice(200, 14, 13);
  return paint(256, [0.7, 2.2], (u, v) => {
    const wave = broad(u, v);
    const ring = 0.5 + 0.5 * Math.sin((u * 14 + wave * 5) * Math.PI * 2);
    const value =
      0.8 +
      0.1 * ring +
      0.12 * (fine(u, v) - 0.5) +
      0.1 * (pore(u, v) - 0.5) +
      0.08 * (wave - 0.5);
    return [value, value * 0.985, value * 0.96];
  });
}

export function plaster(strength = 0.05) {
  const cloud = lattice(5, 5, 21),
    speck = lattice(120, 120, 22);
  return paint(256, [2.6, 2.6], (u, v) =>
    grey(
      0.965 + strength * (cloud(u, v) - 0.5) + strength * (speck(u, v) - 0.5),
    ),
  );
}

export function concrete() {
  const cloud = lattice(4, 4, 31),
    stain = lattice(11, 11, 32),
    speck = lattice(128, 128, 33);
  return paint(256, [3, 3], (u, v) =>
    grey(
      0.86 +
        0.16 * (cloud(u, v) - 0.5) +
        0.12 * (stain(u, v) - 0.5) +
        0.1 * (speck(u, v) - 0.5),
    ),
  );
}

export function lawn() {
  const patch = lattice(6, 6, 41),
    tuft = lattice(48, 48, 42),
    blade = lattice(200, 200, 43);
  return paint(512, [4, 4], (u, v) => {
    const value =
      0.84 +
      0.12 * (patch(u, v) - 0.5) +
      0.22 * (tuft(u, v) - 0.5) +
      0.3 * (blade(u, v) - 0.5);
    return [value, value, value * 0.92];
  });
}

/** Running bond blocks, 0.30 by 0.60 m. */
export function pavers() {
  const speck = lattice(128, 128, 51);
  const random = seeded(52);
  const tones = Array.from({ length: 64 }, random);
  return paint(512, [2.4, 2.4], (u, v) => {
    const row = Math.floor(v * 8);
    const along = u * 4 + (row % 2) * 0.5;
    const column = Math.floor(along) % 4;
    const x = (along % 1) * 0.6,
      y = ((v * 8) % 1) * 0.3;
    const joint = Math.min(x, 0.6 - x, y, 0.3 - y) < 0.008;
    const tone = tones[row * 4 + column]!;
    const value = joint
      ? 0.42
      : 0.78 + 0.26 * (tone - 0.5) + 0.12 * (speck(u, v) - 0.5);
    return [value, value * 0.985, value * 0.97];
  });
}

/** Flat interlocking roof tiles, one course in V and 0.30 m in U. */
export function roofTiles() {
  const speck = lattice(90, 90, 61);
  const random = seeded(62);
  const tones = Array.from({ length: 64 }, random);
  return paint(512, [2.4, 2.72], (u, v) => {
    const row = Math.floor(v * 8);
    const along = u * 8 + (row % 2) * 0.5;
    const column = Math.floor(along) % 8;
    const gap = Math.min(along % 1, 1 - (along % 1)) * 0.3 < 0.006;
    const tone = tones[row * 8 + column]!;
    const lap = (v * 8) % 1 < 0.13 ? 0.68 : 1;
    const value = gap
      ? 0.72
      : 0.86 + 0.08 * (tone - 0.5) + 0.08 * (speck(u, v) - 0.5);
    return grey(value * lap);
  });
}

/** Crowns and gaps of distant trees, seen only as a reflection in the glass. */
export function treeline() {
  const crown = lattice(26, 3, 81),
    leaf = lattice(150, 16, 82);
  return paint(512, [1, 1], (u, v) => {
    const tone = 0.6 * crown(u, v) + 0.4 * leaf(u, v);
    if (tone > 0.42 + 0.42 * (1 - v)) return [0.82, 0.87, 0.9];
    const value = 0.16 + 0.3 * tone;
    return [value, value * 1.06, value * 0.74];
  });
}

/** Afternoon sky for a dome. V runs from the horizon to the zenith. */
export function sky() {
  const a = lattice(6, 5, 71),
    b = lattice(14, 12, 72),
    c = lattice(40, 30, 73);
  const map = paint(512, [1, 1], (u, v) => {
    const up = Math.max(0, (v - 0.5) * 2);
    const low: RGB = [0.94, 0.95, 0.95],
      high: RGB = [0.68, 0.81, 0.92];
    const mix = Math.min(1, Math.pow(up * 1.7, 0.7));
    const puff = 0.55 * a(u, v * 2) + 0.3 * b(u, v * 2) + 0.15 * c(u, v * 2);
    const cloud =
      Math.max(0, Math.min(1, (puff - 0.43) * 3)) *
      0.75 *
      Math.min(1, up * 6) *
      (1 - up * 0.6);
    return [0, 1, 2].map((k) => {
      const base = low[k]! + (high[k]! - low[k]!) * mix;
      return base + (0.97 - base) * cloud;
    }) as RGB;
  });
  return map;
}
