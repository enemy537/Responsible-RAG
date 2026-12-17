import type { HashWorkerMessage } from './hash.worker';

export function abortError(): DOMException {
  return new DOMException('Upload cancelled', 'AbortError');
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === 'AbortError';
}

/** SHA-256 of a file (lowercase hex), computed in a Web Worker. */
export function hashFile(
  file: File,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<string> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(abortError());
    const worker = new Worker(new URL('./hash.worker.ts', import.meta.url), { type: 'module' });
    const finish = () => {
      signal?.removeEventListener('abort', onAbort);
      worker.terminate();
    };
    const onAbort = () => {
      finish();
      reject(abortError());
    };
    signal?.addEventListener('abort', onAbort);

    worker.onmessage = (e: MessageEvent<HashWorkerMessage>) => {
      const msg = e.data;
      if (msg.type === 'progress') return onProgress(msg.fraction);
      finish();
      if (msg.type === 'done') resolve(msg.sha256);
      else reject(new Error(msg.message));
    };
    worker.onerror = (e) => {
      finish();
      reject(new Error(e.message || 'Hashing failed'));
    };
    worker.postMessage(file);
  });
}
