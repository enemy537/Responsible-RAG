/// <reference lib="webworker" />
/** Streams a File through SHA-256 off the main thread. */

import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex } from '@noble/hashes/utils.js';

const CHUNK = 8 * 1024 * 1024;

export type HashWorkerMessage =
  | { type: 'progress'; fraction: number }
  | { type: 'done'; sha256: string }
  | { type: 'error'; message: string };

self.onmessage = async (event: MessageEvent<File>) => {
  const file = event.data;
  const post = (m: HashWorkerMessage) => self.postMessage(m);
  try {
    const hash = sha256.create();
    for (let offset = 0; offset < file.size; offset += CHUNK) {
      const buf = await file.slice(offset, offset + CHUNK).arrayBuffer();
      hash.update(new Uint8Array(buf));
      post({ type: 'progress', fraction: Math.min(1, (offset + CHUNK) / file.size) });
    }
    post({ type: 'done', sha256: bytesToHex(hash.digest()) });
  } catch (err) {
    post({ type: 'error', message: err instanceof Error ? err.message : 'Hashing failed' });
  }
};
