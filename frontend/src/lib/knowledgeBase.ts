/** The two knowledge bases that share one source catalogue. */
export type KnowledgeBase = 'rag' | 'profiles';

export const KNOWLEDGE_BASES: KnowledgeBase[] = ['rag', 'profiles'];

export const KB_LABEL: Record<KnowledgeBase, string> = {
  rag: 'Chat knowledge base',
  profiles: 'Profile knowledge base',
};

export const KB_DESCRIPTION: Record<KnowledgeBase, string> = {
  rag: 'Sources the assistant cites when answering questions.',
  profiles: 'Sources used to generate reader profiles; they are never cited in chat answers.',
};

/** Parse a `?kb=` value; anything unknown (or absent) is the chat knowledge base. */
export function parseKb(value: string | null | undefined): KnowledgeBase {
  return value === 'profiles' ? 'profiles' : 'rag';
}

/** Sources list URL for a knowledge base (the chat one is the default, so no param). */
export function sourcesPath(kb: KnowledgeBase): string {
  return kb === 'profiles' ? '/admin/sources?kb=profiles' : '/admin/sources';
}
