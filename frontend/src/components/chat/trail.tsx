'use client';

import { createContext, useContext } from 'react';

/**
 * Shared state for the trail: which post is highlighted (hover or focus on
 * either the inline post or its card) and which posts the reader has visited.
 * Keys are per message, so [1] in one answer never marks [1] in another.
 */
export interface TrailPostRef {
  messageId: string;
  n: number;
}

export interface TrailContextValue {
  highlight: TrailPostRef | null;
  visited: ReadonlySet<string>;
  setHighlight: (ref: TrailPostRef | null) => void;
  /** Click on an inline post: select its message, reveal and scroll to its card, mark visited. */
  activate: (ref: TrailPostRef) => void;
  /** Mark a post visited without moving anything (opening the source link). */
  markVisited: (ref: TrailPostRef) => void;
}

export const postKey = (messageId: string, n: number) => `${messageId}:${n}`;
export const cardDomId = (messageId: string, n: number) => `post-card-${messageId}-${n}`;

const noop = () => {};

export const TrailContext = createContext<TrailContextValue>({
  highlight: null,
  visited: new Set(),
  setHighlight: noop,
  activate: noop,
  markVisited: noop,
});

export const useTrail = () => useContext(TrailContext);
