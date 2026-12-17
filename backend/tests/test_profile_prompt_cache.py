"""The audience prompt is generated once per profile, stored on the user and reused."""

import pytest

from responsible_rag.data import schema
from responsible_rag.data.client import get_table
from responsible_rag.data.users import ProfileRepository, UserRepository
from responsible_rag.rag.profile_prompt import DEFAULT_SYSTEM_PROMPT, build_profile_prompt


class CountingGenerator:
    """Stands in for ProfileGeneratorService and counts generations."""

    def __init__(self, fail_search: bool = False) -> None:
        self.calls = 0
        self.last_search_failed = fail_search
        self.last_source_titles = ["Seniors and AI"]

    def generate_prompt(self, *, user_profile, user_query="", retrieved_documents=""):
        self.calls += 1
        assert user_query == "" and retrieved_documents == ""  # independent of the question
        return f"prompt #{self.calls} for {user_profile['age_group']}"


@pytest.fixture()
def repos(ddb):
    table = get_table(schema.USERS)
    users = UserRepository(table)
    user = users.insert({"email": "a@example.org", "role": "user", "provider": "email"})
    profiles = ProfileRepository(table)
    profiles.upsert(user["user_id"], {"profile_mode": "full", "age_range": "65_plus"})
    return users, profiles, user["user_id"]


def audience_prompt(profiles, user_id, generator):
    profile, stored = profiles.get_with_prompt(user_id)
    return build_profile_prompt(
        profile, generator, stored, save=lambda record: profiles.save_prompt(user_id, record)
    )


def test_prompt_is_generated_once_then_reused(repos):
    _, profiles, user_id = repos
    generator = CountingGenerator()

    first = audience_prompt(profiles, user_id, generator)
    second = audience_prompt(profiles, user_id, generator)

    assert first == second == "prompt #1 for Senior (65+ years)"
    assert generator.calls == 1
    _, stored = profiles.get_with_prompt(user_id)
    assert stored["prompt"] == first and stored["sources"] == ["Seniors and AI"]


def test_changing_the_profile_regenerates_the_prompt(repos):
    _, profiles, user_id = repos
    generator = CountingGenerator()
    audience_prompt(profiles, user_id, generator)

    profiles.upsert(user_id, {"age_range": "18_30"})
    prompt = audience_prompt(profiles, user_id, generator)

    assert prompt == "prompt #2 for Young adult (18–30 years)"
    assert audience_prompt(profiles, user_id, generator) == prompt
    assert generator.calls == 2


def test_prompt_built_after_a_failed_search_is_not_stored(repos):
    _, profiles, user_id = repos

    audience_prompt(profiles, user_id, CountingGenerator(fail_search=True))

    assert profiles.get_with_prompt(user_id)[1] is None


def test_general_mode_uses_the_default_prompt_without_generating(repos):
    _, profiles, user_id = repos
    profiles.upsert(user_id, {"profile_mode": "general"})
    generator = CountingGenerator()

    assert audience_prompt(profiles, user_id, generator) == DEFAULT_SYSTEM_PROMPT
    assert generator.calls == 0


def test_erasing_personal_data_removes_the_stored_prompt(repos):
    users, profiles, user_id = repos
    audience_prompt(profiles, user_id, CountingGenerator())

    users.clear_personal_data(user_id)

    assert profiles.get_with_prompt(user_id) == (None, None)


def test_changing_the_profiles_kb_clears_every_stored_prompt(repos):
    from responsible_rag.api.services.source_service import SourceService
    from responsible_rag.data.sources import SourceRepository

    _, profiles, user_id = repos
    audience_prompt(profiles, user_id, CountingGenerator())
    catalog = SourceRepository(get_table(schema.SOURCES))
    catalog.create({"source_id": "chat-1", "title": "Chat", "source_type": "pdf", "kb": "rag"})
    catalog.create({"source_id": "prof-1", "title": "Seniors", "source_type": "pdf", "kb": "profiles"})
    vectors = type("V", (), {"delete_by_source": lambda self, index, sid: None})()
    service = SourceService(catalog=catalog, vectors=vectors)

    service.delete_source("chat-1")  # the chat KB does not affect audience prompts
    assert profiles.get_with_prompt(user_id)[1] is not None

    service.delete_source("prof-1")
    assert profiles.get_with_prompt(user_id)[1] is None
