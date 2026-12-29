// Run once after Vite. Keep the identity representation for clients without gzip.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';

let original = 0;
let compressed = 0;
let count = 0;
function compress(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const file = join(dir, entry.name);
    if (entry.isDirectory()) {
      compress(file);
    } else if (entry.isFile() && /\.(?:m?js|css|svg|json|wasm)$/.test(entry.name)) {
      const raw = readFileSync(file);
      if (raw.length < 1024) continue;
      const packed = gzipSync(raw, { level: 6 });
      if (packed.length >= raw.length) continue;
      writeFileSync(file + '.gz', packed);
      original += raw.length;
      compressed += packed.length;
      count++;
    }
  }
}
compress('dist/assets');
if (!count) throw new Error('Expected compressible Vite assets');
console.log('Static gzip: %d assets, %d bytes -> %d bytes', count, original, compressed);
