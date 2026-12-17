/**
 * Admin upload endpoints (multipart upload and URL ingestion).
 *
 * This is the only file that knows the wire format of the upload API
 * (agreed with backend task B3). `../upload/multipart.ts` depends on it
 * through the types below and nothing else.
 */

import { ApiError, apiRequest, authHeaderFor } from '../client';
import type { KnowledgeBase } from '../../knowledgeBase';

/** Source fields sent with an upload or a URL ingest (snake_case, as stored). */
export type SourceMetadataPayload = Record<string, unknown> & {
  /** Knowledge base to index into (server default: chat). */
  kb?: KnowledgeBase;
};

export interface UploadInitRequest {
  filename: string;
  size: number;
  content_type: string;
  sha256: string;
  metadata: SourceMetadataPayload;
}

export interface UploadPart {
  /** 1-based part number. */
  n: number;
  /** Presigned (S3) or same-origin (local) URL to PUT the raw bytes to. */
  url: string;
}

export interface UploadInitResponse {
  source_id: string;
  upload_id: string;
  /** Bytes per part; the last part may be shorter. */
  part_size: number;
  parts: UploadPart[];
}

export interface CompletedPart {
  n: number;
  etag: string;
}

export const uploadEndpoints = {
  initiate: (body: UploadInitRequest) =>
    apiRequest<UploadInitResponse>('POST', '/admin/sources/uploads', body),

  complete: (sourceId: string, parts: CompletedPart[]) =>
    apiRequest<{ source_id: string; status: string }>(
      'POST',
      `/admin/sources/uploads/${sourceId}/complete`,
      { parts },
    ),

  abort: (sourceId: string) =>
    apiRequest<unknown>('DELETE', `/admin/sources/uploads/${sourceId}`),

  /** Ingest a web page by URL. */
  addUrl: (url: string, metadata: SourceMetadataPayload) =>
    apiRequest<{ source_id: string; status: string }>('POST', '/admin/sources/url', {
      url,
      metadata,
    }),
};

/**
 * PUT one part and resolve with its ETag. XHR (not fetch) so the browser
 * reports upload progress. The Authorization header is only sent to
 * same-origin URLs (local backend); a presigned S3 URL must not get one.
 */
export function putPart(
  url: string,
  body: Blob,
  onProgress: (loaded: number) => void,
  signal: AbortSignal,
): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', url);
    for (const [k, v] of Object.entries(authHeaderFor(url))) xhr.setRequestHeader(k, v);

    xhr.upload.onprogress = (e) => onProgress(e.loaded);
    xhr.onload = () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        return reject(new ApiError(`Part upload failed (HTTP ${xhr.status})`, xhr.status));
      }
      const etag = xhr.getResponseHeader('ETag');
      if (!etag) {
        return reject(
          new ApiError('Upload target did not return an ETag (expose it in the CORS config)', 0),
        );
      }
      resolve(etag);
    };
    xhr.onerror = () => reject(new ApiError('Network error during upload', 0));
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'));

    const onAbort = () => xhr.abort();
    signal.addEventListener('abort', onAbort, { once: true });
    xhr.onloadend = () => signal.removeEventListener('abort', onAbort);
    if (signal.aborted) return xhr.abort();
    xhr.send(body);
  });
}
