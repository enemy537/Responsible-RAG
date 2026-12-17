/** Cursor-paged list response shared by every list endpoint. */
export interface Page<T> {
  items: T[];
  /** Opaque cursor for the next page, or null when this is the last one. */
  next_cursor: string | null;
}

/** Query parameters shared by every paged list endpoint. */
export interface PageParams {
  cursor?: string | null;
  limit?: number;
}
