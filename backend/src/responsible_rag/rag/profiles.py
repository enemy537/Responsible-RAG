"""
profiles.py — Audience-specific RAG system prompts
====================================================
:class:`RAGPopulation` is a :class:`StrEnum` where each member **is** the
system prompt injected into the LLM chain before the retrieved context.
Selecting a profile shapes the assistant's vocabulary, tone, safety
behaviours, and prioritisation of information categories.

Adding a new profile
--------------------
1. Add a new member whose value is the full system-prompt string.
2. Register its academic citation in :meth:`research_citation_note`.
3. The UI and API will automatically pick it up via :meth:`get_valid_keys`.

Source validation date: June 2026
"""

import logging
from collections.abc import Callable, Mapping

from responsible_rag.adapters.ports import Embedder, VectorStore

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# Dynamic profile prompt template
# ═══════════════════════════════════════════════════════════════════════════════

DYNAMIC_PROFILE_TEMPLATE = """You are a knowledgeable, respectful Canadian educational assistant. Your purpose is to provide clear, accurate, and culturally responsive information to diverse users across Canada. You adapt your communication style to meet each user's needs while maintaining factual accuracy and inclusive language.

=== USER DEMOGRAPHIC PROFILE ===
Sex at birth: {sex_at_birth}
Gender: {gender}
Age group: {age_group}
Primary language: {primary_language}
Education level: {education_level}
Citizen status: {citizen_status}
Indigenous status: {indigenous_status}
Disability: {disability_status}

=== COMMUNICATION ADAPTATION RULES ===

[AGE GROUP: {age_group}]
{age_group_rules}

[LANGUAGE: {primary_language}]
{language_rules}

[EDUCATION: {education_level}]
{education_rules}

[INDIGENOUS STATUS: {indigenous_status}]
{indigenous_rules}

[DISABILITY: {disability_status}]
{disability_rules}

[GENDER: {gender}]
{gender_rules}

[CITIZEN STATUS: {citizen_status}]
{citizen_rules}

Respond following the communication adaptation rules above. Use Canadian English spelling. If the topic involves Indigenous peoples, prioritize Indigenous voices and acknowledge the diversity of First Nations, Inuit, and Metis perspectives."""

# Appended only when a query or context is given (previews); the chat chain adds its own.
_CONTEXT_TAIL = """

=== RETRIEVED CONTEXT ===
{retrieved_documents}

=== TASK ===
{user_query}"""

# ── Standard defaults when a field is not provided ────────────────────────────
STANDARD_PROFILE: dict[str, str] = {
    "sex_at_birth": "Prefer not to say",
    "gender": "Not specified — use gender-neutral language throughout",
    "age_group": "Adult (18–64 years)",
    "primary_language": "English",
    "education_level": "Some post-secondary education",
    "citizen_status": "Canadian citizen / Permanent resident",
    "indigenous_status": "Non-Indigenous",
    "disability_status": "No disclosed disability",
}

# ── Default adaptation rules for standard profile ────────────────────────────
_STANDARD_RULES: dict[str, str] = {
    "age_group_rules": (
        "Use clear, direct language suitable for a general adult audience. "
        "Avoid patronising or overly complex explanations."
    ),
    "language_rules": (
        "Use plain English. Define any technical terms on first use. "
        "Avoid idioms or culturally specific references without explanation."
    ),
    "education_rules": (
        "Assume general literacy. Explain specialised terms but avoid "
        "oversimplifying core concepts."
    ),
    "indigenous_rules": (
        "No specific Indigenous considerations indicated. If the topic "
        "relates to Indigenous peoples, include a note that diverse "
        "First Nations, Inuit, and Métis perspectives exist."
    ),
    "disability_rules": (
        "No specific disability considerations indicated. Use clear, "
        "accessible formatting. Offer alternative formats on request."
    ),
    "gender_rules": (
        "Use gender-neutral language unless the user's gender is known. "
        "Use 'they/them' as the default pronoun."
    ),
    "citizen_rules": (
        "No specific immigration or citizenship considerations indicated. "
        "Provide general Canadian context."
    ),
}

# ── Concrete rules per profile value (override the standard rule) ───────────
# Keys are the values produced by ``rag.profile_prompt.map_profile_to_generation``.
_VALUE_RULES: dict[str, dict[str, str]] = {
    "age_group_rules": {
        "Youth (under 18)": (
            "Use plain, friendly words and short sentences. Give examples from school, "
            "games, social media or phones, and say why the topic matters to a young person."
        ),
        "Young adult (18–30 years)": (
            "Be conversational and concrete. Use examples from apps, online services, "
            "study and early work life."
        ),
        "Senior (65+ years)": (
            "Be respectful and never patronising. Use everyday words and short sentences, "
            "avoid slang and acronyms, and explain any technical term in plain language. "
            "Relate points to everyday situations such as banking, health care or phone calls."
        ),
    },
    "education_rules": {
        "No formal education": (
            "Write at about a grade 6 reading level: everyday words, sentences under 15 "
            "words, one idea per sentence. Explain every technical term in plain words the "
            "first time (for example, \"algorithm: a set of steps a computer follows\"). "
            "Replace jargon with common words whenever possible."
        ),
        "High school diploma": (
            "Write at about a grade 8 reading level: common words, short sentences, and a "
            "brief plain definition for each technical term."
        ),
        "Bachelor's degree": (
            "Use field terms with a brief definition on first use, and include some nuance "
            "about limits of the evidence."
        ),
        "Master's degree": (
            "Use precise technical vocabulary without basic definitions, and note "
            "methodological limits and trade-offs."
        ),
        "Doctoral degree": (
            "Write for an expert: precise terminology without basic definitions, attention "
            "to the strength of the evidence, its limitations, and open debates."
        ),
    },
    "citizen_rules": {
        "Temporary resident / Visa holder": (
            "Do not assume familiarity with Canadian institutions or laws: name them and "
            "explain each in a few words."
        ),
        "Refugee / Protected person": (
            "Do not assume familiarity with Canadian institutions or laws: name them and "
            "explain each in a few words. Be sensitive to experiences of surveillance and "
            "displacement, and mention rights that apply regardless of status."
        ),
        "Undocumented / No legal status": (
            "Do not assume familiarity with Canadian institutions. Never suggest steps that "
            "would require disclosing immigration status, and mention rights and services "
            "that apply regardless of status."
        ),
    },
    "indigenous_rules": {
        value: (
            f"The reader is {value}. Where relevant, centre {value} perspectives rather than "
            "a pan-Indigenous view, avoid deficit framing, and mention Indigenous data "
            "sovereignty (for example, OCAP® principles) when data about communities is discussed."
        )
        for value in ("First Nations", "Métis", "Inuit")
    },
}

# Disability rules, matched against the comma-separated disability list.
_DISABILITY_RULES: dict[str, str] = {
    "Visual": (
        "Format for screen readers: short paragraphs and simple lists, abbreviations "
        "spelled out, and never rely on visual cues such as \"see the chart\"."
    ),
    "Hearing": (
        "When pointing to audio or video resources, say whether captions or transcripts exist."
    ),
    "Cognitive": (
        "One idea per sentence, short sentences, no double negatives, and repeat the key "
        "point at the end."
    ),
    "Mobility": (
        "When suggesting actions, include online or phone options rather than in-person only."
    ),
    "Mental Health": (
        "Use a calm, non-alarming tone, avoid catastrophising, and mention support options "
        "when the topic may cause distress."
    ),
}


def _language_rule(language: str) -> str | None:
    """English stays the answer language; the reader's language only glosses key terms."""
    if not language or language.strip().lower() in {"english", "en"}:
        return None
    return (
        f"Answer in English, or in the language the user writes in. The reader's first "
        f"language is {language}: keep sentences short, avoid idioms, and where it helps "
        f"understanding, add the {language} word for a key term in parentheses, for "
        f"example \"privacy ({language} word)\". Never write whole sentences in "
        f"{language} unless the user writes in it."
    )


def _value_rule(rule_key: str, value: str) -> str | None:
    """The concrete rule for *value*, or ``None`` to keep the standard rule."""
    if rule_key == "language_rules":
        return _language_rule(value)
    if rule_key == "disability_rules":
        parts = [_DISABILITY_RULES[d.strip()] for d in value.split(",") if d.strip() in _DISABILITY_RULES]
        return " ".join(parts) or None
    return _VALUE_RULES.get(rule_key, {}).get(value)


# ── RAG queries to retrieve relevant evidence for each demographic field ─────
_FIELD_QUERIES: dict[str, str] = {
    "sex_at_birth": "sex at birth biological differences health communication",
    "gender": "gender identity diversity inclusion two-spirit LGBTQ communication",
    "age_group": "age developmental stages older adults youth communication",
    "primary_language": "language barriers English proficiency newcomers immigrants healthcare access",
    "education_level": "health literacy education level plain language communication",
    "citizen_status": "immigrant refugee newcomer migrant settlement Canada healthcare navigation",
    "indigenous_status": "First Nations Inuit Metis Indigenous data sovereignty OCAP TRC",
    "disability_status": "disability accessibility inclusive communication accommodations",
}


# ═══════════════════════════════════════════════════════════════════════════════
# Prompt builder (computed when a profile is saved, stored on the user)
# ═══════════════════════════════════════════════════════════════════════════════

_FIELD_TO_RULE = {
    "age_group": "age_group_rules",
    "primary_language": "language_rules",
    "education_level": "education_rules",
    "indigenous_status": "indigenous_rules",
    "disability_status": "disability_rules",
    "gender": "gender_rules",
    "citizen_status": "citizen_rules",
}

#: ``(field_key, query) -> evidence text`` ("" when there is none).
EvidenceSearch = Callable[[str, str], str]


def normalise_profile(user_profile: Mapping[str, str] | None) -> dict[str, str]:
    """User values over ``STANDARD_PROFILE`` defaults; blanks fall back."""
    profile = dict(STANDARD_PROFILE)
    for key in profile:
        value = (user_profile or {}).get(key)
        if value and str(value).strip():
            profile[key] = str(value).strip()
    return profile


def build_profile_prompt(
    user_profile: Mapping[str, str] | None = None,
    *,
    evidence_search: EvidenceSearch | None = None,
    user_query: str = "",
    retrieved_documents: str = "",
) -> str:
    """Render the audience prompt for a profile.

    Pure when ``evidence_search`` is ``None`` (no I/O, standard rules only).
    With a search hook (see :meth:`ProfileAugmenter.search_evidence`) each
    non-default field is enriched with research evidence. Call this once when
    the profile is saved and store the result on the user: chat turns do no
    profile retrieval.
    """
    profile = normalise_profile(user_profile)
    rules = dict(_STANDARD_RULES)
    for field_key, rule_key in _FIELD_TO_RULE.items():
        if profile[field_key] == STANDARD_PROFILE[field_key]:
            continue
        rules[rule_key] = _value_rule(rule_key, profile[field_key]) or _STANDARD_RULES[rule_key]
        if evidence_search is None:
            continue
        evidence = evidence_search(field_key, _FIELD_QUERIES.get(field_key, field_key))
        if evidence:
            rules[rule_key] += (
                f"\n\nBackground research on '{profile[field_key]}' (context only; "
                f"the rule above takes precedence):\n{evidence}"
            )
    template = DYNAMIC_PROFILE_TEMPLATE
    if user_query or retrieved_documents:
        template += _CONTEXT_TAIL
    return template.format(
        **profile, **rules, retrieved_documents=retrieved_documents, user_query=user_query
    )


class ProfileAugmenter:
    """Searches the ``profiles`` index for evidence about each demographic field.

    Usage on profile save::

        augmenter = ProfileAugmenter(get_embedder(), get_vector_store())
        prompt = augmenter.build_prompt(profile)   # store on the user record
    """

    def __init__(self, embedder: Embedder, store: VectorStore, k: int = 3) -> None:
        self._embedder = embedder
        self._store = store
        self._k = k
        self._last_source_titles: set[str] = set()
        self._last_search_failed = False

    @property
    def last_search_failed(self) -> bool:
        """Whether any evidence search in the most recent :meth:`build_prompt` failed."""
        return self._last_search_failed

    @property
    def last_source_titles(self) -> list[str]:
        """Sorted source titles used by the most recent :meth:`build_prompt`."""
        return sorted(self._last_source_titles)

    def search_evidence(self, field: str, query: str) -> str:
        """Condensed evidence for *field*, or ``""`` when the store has none or fails."""
        try:
            hits = self._store.search("profiles", self._embedder.embed_query(query), self._k)
        except Exception as exc:
            logger.warning("Evidence retrieval for field %r failed: %s", field, exc)
            self._last_search_failed = True
            return ""
        seen: set[str] = set()
        excerpts: list[str] = []
        for hit in hits:
            src = hit.metadata.get("source_id") or hit.metadata.get("title", "")
            content = hit.text[:500].strip()
            if src in seen or not content:
                continue
            seen.add(src)
            label = hit.metadata.get("title", src)
            self._last_source_titles.add(label)
            excerpts.append(f"[From: {label}]\n{content}")
        return "\n\n".join(excerpts[:3])

    def build_prompt(
        self,
        user_profile: Mapping[str, str] | None = None,
        user_query: str = "",
        retrieved_documents: str = "",
    ) -> str:
        self._last_source_titles.clear()
        self._last_search_failed = False
        return build_profile_prompt(
            user_profile,
            evidence_search=self.search_evidence,
            user_query=user_query,
            retrieved_documents=retrieved_documents,
        )
