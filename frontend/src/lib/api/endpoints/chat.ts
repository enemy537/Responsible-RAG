/** Chat (RAG) and conversation endpoints. */

import { apiRequest } from '../client';
import type { PageParams } from '../types/page';
import type {
  ChatRequestDTO,
  ChatResponseDTO,
  ChatStartersDTO,
  ConversationListResponseDTO,
  ConversationListItemDTO,
  ConversationResponseDTO,
  CreateConversationDTO,
  MessageDTO,
  MessageListResponseDTO,
} from '../types/chat';

function pageQuery(cursor: string | null | undefined, limit: number): string {
  const q = new URLSearchParams({ limit: String(limit) });
  if (cursor) q.set('cursor', cursor);
  return q.toString();
}

export const chatEndpoints = {
  /** Send a question and receive a RAG answer with citations. */
  send: (body: ChatRequestDTO) =>
    apiRequest<ChatResponseDTO>('POST', '/chat', body),

  /** Suggested example questions for the welcome screen. */
  starters: () => apiRequest<ChatStartersDTO>('GET', '/chat/starters'),
};

export const conversationEndpoints = {
  /** List the current user's conversations. */
  list: ({ cursor, limit = 50 }: PageParams = {}) =>
    apiRequest<ConversationListResponseDTO>(
      'GET',
      `/chat/conversations?${pageQuery(cursor, limit)}`,
    ),

  /** List up to `maxPages` pages of conversations, following the cursor. */
  listAll: async (maxPages = 4) => {
    const items: ConversationListItemDTO[] = [];
    let cursor: string | null = null;
    for (let i = 0; i < maxPages; i++) {
      const page: ConversationListResponseDTO = await conversationEndpoints.list({ cursor });
      items.push(...page.conversations);
      cursor = page.next_cursor;
      if (!cursor) break;
    }
    return items;
  },

  /** Create an empty conversation. */
  create: (body: CreateConversationDTO = {}) =>
    apiRequest<ConversationResponseDTO>('POST', '/chat/conversations', body),

  /** Get a conversation's metadata. */
  get: (id: string) =>
    apiRequest<ConversationResponseDTO>('GET', `/chat/conversations/${id}`),

  /** One page of a conversation's messages, oldest first. */
  messages: (id: string, { cursor, limit = 100 }: PageParams = {}) =>
    apiRequest<MessageListResponseDTO>(
      'GET',
      `/chat/conversations/${id}/messages?${pageQuery(cursor, limit)}`,
    ),

  /** Every message of a conversation, following the cursor (capped at `maxPages`). */
  allMessages: async (id: string, maxPages = 20) => {
    const items: MessageDTO[] = [];
    let cursor: string | null = null;
    for (let i = 0; i < maxPages; i++) {
      const page: MessageListResponseDTO = await conversationEndpoints.messages(id, { cursor });
      items.push(...page.messages);
      cursor = page.next_cursor;
      if (!cursor) break;
    }
    return items;
  },

  /** Rename a conversation. */
  rename: (id: string, title: string) =>
    apiRequest<ConversationResponseDTO>('PUT', `/chat/conversations/${id}`, {
      title,
    }),

  /** Delete a conversation and its messages. */
  delete: (id: string) =>
    apiRequest<{ status: string }>('DELETE', `/chat/conversations/${id}`),
};

export const healthEndpoints = {
  /** Backend liveness probe. */
  ping: () => apiRequest<{ status: string }>('GET', '/health'),
};
