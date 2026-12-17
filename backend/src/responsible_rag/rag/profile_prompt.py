"""Mapping of stored user profiles to audience-aware prompts, generated once and stored.

The audience prompt depends only on the profile (the evidence queries are fixed
per field), so it is generated when first needed, stored on the user item
(``users.profile_prompt``) with a key of the profile it was built from, and
reused on every later turn until the profile (or ``PROMPT_VERSION``) changes.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime

logger = logging.getLogger(__name__)

#: Bump when the template or the evidence queries change, to regenerate stored prompts.
PROMPT_VERSION = "2"

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful, polite AI assistant. Answer the user's question "
    "concisely and clearly. Be respectful and direct."
)

AGE_MAP: dict[str, str] = {
    "under_18": "Youth (under 18)",
    "18_30": "Young adult (18–30 years)",
    "31_50": "Adult (31–50 years)",
    "51_65": "Middle-aged adult (51–65 years)",
    "65_plus": "Senior (65+ years)",
    "prefer_not_to_say": "Adult",
}

EDUCATION_MAP: dict[str, str] = {
    "no_formal": "No formal education",
    "high_school": "High school diploma",
    "some_college": "Some post-secondary education",
    "bachelors": "Bachelor's degree",
    "masters": "Master's degree",
    "doctoral": "Doctoral degree",
}

IMMIGRATION_MAP: dict[str, str] = {
    "citizen": "Canadian citizen",
    "permanent_resident": "Permanent resident",
    "temporary_resident": "Temporary resident / Visa holder",
    "refugee": "Refugee / Protected person",
    "undocumented": "Undocumented / No legal status",
}

INDIGENOUS_MAP: dict[str, str] = {
    "first_nations": "First Nations",
    "metis": "Métis",
    "inuit": "Inuit",
    "non_indigenous": "Non-Indigenous",
}


def _humanise(values: list[str]) -> str:
    """Render snake_case identifiers as a comma-separated human-readable list."""
    return ", ".join(value.replace("_", " ").title() for value in values if value)


def map_profile_to_generation(profile_doc: dict) -> dict[str, str]:
    """Translate stored profile fields into ProfileAugmenter inputs."""
    mapped: dict[str, str] = {}

    age = profile_doc.get("age_range")
    if age in AGE_MAP:
        mapped["age_group"] = AGE_MAP[age]

    genders = profile_doc.get("gender_identity") or []
    if genders:
        mapped["gender"] = _humanise(genders)

    if profile_doc.get("primary_language"):
        mapped["primary_language"] = profile_doc["primary_language"]

    education = profile_doc.get("education_level")
    if education in EDUCATION_MAP:
        mapped["education_level"] = EDUCATION_MAP[education]

    immigration = profile_doc.get("immigration_status")
    if immigration in IMMIGRATION_MAP:
        mapped["citizen_status"] = IMMIGRATION_MAP[immigration]

    indigenous = profile_doc.get("indigenous_identity")
    if indigenous in INDIGENOUS_MAP:
        mapped["indigenous_status"] = INDIGENOUS_MAP[indigenous]

    disabilities = profile_doc.get("disability") or []
    if disabilities:
        mapped["disability_status"] = (
            _humanise(disabilities) if "none" not in disabilities else "No disclosed disability"
        )

    return mapped


def profile_prompt_key(mapped: dict[str, str]) -> str:
    """Identify the inputs of an audience prompt: same key, same prompt."""
    payload = json.dumps({"version": PROMPT_VERSION, "profile": mapped}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def build_profile_prompt(
    profile_doc: dict | None,
    generator,
    stored: dict | None = None,
    save: Callable[[dict], None] | None = None,
) -> str:
    """The user's audience prompt: the stored one when still current, else generated once.

    *stored* is the user's ``profile_prompt`` record; *save* persists a newly
    generated one. A prompt built while an evidence search failed is used but
    not stored, so the next turn tries again.
    """
    if not profile_doc or profile_doc.get("profile_mode") == "general":
        return DEFAULT_SYSTEM_PROMPT

    mapped = map_profile_to_generation(profile_doc)
    if not mapped:
        return DEFAULT_SYSTEM_PROMPT

    key = profile_prompt_key(mapped)
    if stored and stored.get("key") == key and stored.get("prompt"):
        return stored["prompt"]

    prompt = generator.generate_prompt(user_profile=mapped)
    if save is not None and not generator.last_search_failed:
        try:
            save({
                "key": key,
                "prompt": prompt,
                "sources": generator.last_source_titles,
                "generated_at": datetime.now(UTC).isoformat(),
            })
        except Exception as exc:  # storing is an optimisation: never fail the turn
            logger.warning("Could not store the audience prompt: %s", exc)
    return prompt
