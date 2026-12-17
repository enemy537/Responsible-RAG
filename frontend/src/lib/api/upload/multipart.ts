/** Orchestrates a resumable-style multipart upload: hash, initiate, PUT parts, complete. */

import { ApiError } from '../client';
import { uploadEndpoints, putPart, type CompletedPart, type SourceMetadataPayload } from '../endpoints/uploads';
import { abortError, hashFile, isAbortError } from './hash';

export const PART_CONCURRENCY = 4;
const MAX_ATTEMPTS = 3;
const RETRY_BASE_MS = 500;

export type UploadPhase = 'hashing' | 'uploading' | 'completing';

export interface UploadProgress {
  phase: UploadPhase;
  /** Overall progress, 0 to 1 (hashing counts for the first 10%). */
  fraction: number;
}

export interface UploadOptions {
  metadata: SourceMetadataPayload;
  onProgress?: (p: UploadProgress) => void;
  /** Aborting cancels in-flight work and aborts the multipart upload server-side. */
  signal?: AbortSignal;
}

const HASH_SHARE = 0.1;

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal.addEventListener(
      'abort',
      () => {
        clearTimeout(t);
        reject(abortError());
      },
      { once: true },
    );
  });

/** 4xx other than timeouts/throttling will not succeed on retry. */
function retryable(err: unknown): boolean {
  if (isAbortError(err)) return false;
  if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
    return err.status === 408 || err.status === 429;
  }
  return true;
}

/** Upload `file` and return the new source id. Rejects with an AbortError on cancel. */
export async function uploadSourceFile(file: File, opts: UploadOptions): Promise<string> {
  const { metadata, onProgress, signal } = opts;
  const external = signal ?? new AbortController().signal;

  const sha256 = await hashFile(
    file,
    (f) => onProgress?.({ phase: 'hashing', fraction: f * HASH_SHARE }),
    external,
  );

  const init = await uploadEndpoints.initiate({
    filename: file.name,
    size: file.size,
    content_type: file.type || 'application/octet-stream',
    sha256,
    metadata,
  });

  // Stops sibling parts as soon as one fails permanently.
  const run = new AbortController();
  const stop = () => run.abort();
  external.addEventListener('abort', stop, { once: true });
  if (external.aborted) run.abort();

  const loaded = new Map<number, number>();
  const report = (phase: UploadPhase) => {
    let sum = 0;
    loaded.forEach((v) => (sum += v));
    const frac = file.size === 0 ? 1 : Math.min(1, sum / file.size);
    onProgress?.({ phase, fraction: HASH_SHARE + frac * (1 - HASH_SHARE) });
  };

  const done: CompletedPart[] = [];
  const queue = [...init.parts];

  const sendPart = async (part: { n: number; url: string }) => {
    const start = (part.n - 1) * init.part_size;
    const blob = file.slice(start, Math.min(start + init.part_size, file.size));
    for (let attempt = 1; ; attempt++) {
      try {
        const etag = await putPart(
          part.url,
          blob,
          (l) => {
            loaded.set(part.n, l);
            report('uploading');
          },
          run.signal,
        );
        loaded.set(part.n, blob.size);
        report('uploading');
        done.push({ n: part.n, etag });
        return;
      } catch (err) {
        loaded.set(part.n, 0);
        if (attempt >= MAX_ATTEMPTS || !retryable(err)) throw err;
        await sleep(RETRY_BASE_MS * 2 ** (attempt - 1), run.signal);
      }
    }
  };

  const lane = async () => {
    for (let part = queue.shift(); part; part = queue.shift()) {
      await sendPart(part);
    }
  };

  try {
    await Promise.all(
      Array.from({ length: Math.min(PART_CONCURRENCY, queue.length) }, () =>
        lane().catch((err) => {
          run.abort();
          throw err;
        }),
      ),
    );
    if (external.aborted) throw abortError();
    onProgress?.({ phase: 'completing', fraction: 1 });
    await uploadEndpoints.complete(
      init.source_id,
      done.sort((a, b) => a.n - b.n),
    );
    return init.source_id;
  } catch (err) {
    // Best effort: free the partial upload; the original error matters more.
    await uploadEndpoints.abort(init.source_id).catch(() => undefined);
    throw external.aborted ? abortError() : err;
  } finally {
    external.removeEventListener('abort', stop);
  }
}
