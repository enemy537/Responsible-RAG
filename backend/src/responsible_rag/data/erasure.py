"""Cascade deletes for a user's data (account deletion and right to erasure)."""

from responsible_rag.data.conversations import ConversationRepository, MessageRepository
from responsible_rag.data.feedback import FeedbackRepository
from responsible_rag.data.users import UserRepository


def erase_user_data(
    user_id: str,
    *,
    users: UserRepository,
    conversations: ConversationRepository,
    messages: MessageRepository,
    feedback: FeedbackRepository,
    delete_account: bool,
) -> None:
    """Delete a user's conversations, messages, feedback and inline profile/consent.

    With ``delete_account`` the user item goes too. Conversations past their
    ``ttl`` that DynamoDB has not reaped yet are included.
    """
    conversation_ids = conversations.ids_for_user(user_id, include_expired=True)
    messages.delete_for_conversations(conversation_ids)
    feedback.delete_for_conversations(conversation_ids)
    feedback.delete_for_user(user_id)
    conversations.delete_for_user(user_id)
    if delete_account:
        users.delete_by_id(user_id)
    else:
        users.clear_personal_data(user_id)
