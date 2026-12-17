import { BASE_URL } from '@/lib/api';

/**
 * Extracts Open Graph metadata from a URL via API route.
 * Returns partial source metadata that can be used to pre-populate the metadata form.
 */
export interface ExtractedMetadata {
  title: string | null;
  authors: string[];
  publicationDate: string | null;
  publisher: string | null;
  description: string | null;
  thumbnailUrl: string | null;
  language: string | null;
}

export async function extractMetadataFromUrl(url: string): Promise<ExtractedMetadata> {
  try {
    const response = await fetch(`${BASE_URL}/metadata?url=${encodeURIComponent(url)}`);
    if (!response.ok) {
      throw new Error('Failed to fetch metadata');
    }
    return await response.json();
  } catch {
    return {
      title: null,
      authors: [],
      publicationDate: null,
      publisher: null,
      description: null,
      thumbnailUrl: null,
      language: null,
    };
  }
}
