"""Re-export of every API schema for convenient importing."""

from responsible_rag.api.schemas.admin_alert import AdminAlertListResponse, AdminAlertResponse
from responsible_rag.api.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from responsible_rag.api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatStreamRequest,
    CitationSchema,
    ConversationListItem,
    ConversationListResponse,
    ConversationResponse,
    CreateConversationRequest,
    MessageResponse,
    RenameConversationRequest,
)
from responsible_rag.api.schemas.common import (
    ErrorResponse,
    PaginatedResponse,
    PaginationParams,
    StatsResponse,
)
from responsible_rag.api.schemas.feedback import (
    FeedbackResponse,
    FeedbackSubmitRequest,
    MessageFeedbackRequest,
)
from responsible_rag.api.schemas.profile import (
    AdaptationField,
    ConsentResponse,
    ConsentUpdateRequest,
    GenerateProfileRequest,
    GenerateProfileResponse,
    ProfileMode,
    ProfileResponse,
    ProfileUpdateRequest,
)
from responsible_rag.api.schemas.source import (
    SourceCreateRequest,
    SourceListResponse,
    SourceResponse,
    SourceType,
    SourceUpdateRequest,
    UploadResponse,
    URLUploadRequest,
    YouTubeUploadRequest,
)

__all__ = [
    "AdaptationField",
    "AdminAlertListResponse",
    "AdminAlertResponse",
    "ChatRequest",
    "ChatResponse",
    "ChatStreamRequest",
    "CitationSchema",
    "ConsentResponse",
    "ConsentUpdateRequest",
    "ConversationListItem",
    "ConversationListResponse",
    "ConversationResponse",
    "CreateConversationRequest",
    "ErrorResponse",
    "FeedbackResponse",
    "FeedbackSubmitRequest",
    "ForgotPasswordRequest",
    "GenerateProfileRequest",
    "GenerateProfileResponse",
    "LoginRequest",
    "MessageFeedbackRequest",
    "MessageResponse",
    "PaginatedResponse",
    "PaginationParams",
    "ProfileMode",
    "ProfileResponse",
    "ProfileUpdateRequest",
    "RegisterRequest",
    "RenameConversationRequest",
    "SourceCreateRequest",
    "SourceListResponse",
    "SourceResponse",
    "SourceType",
    "SourceUpdateRequest",
    "StatsResponse",
    "TokenResponse",
    "UploadResponse",
    "URLUploadRequest",
    "YouTubeUploadRequest",
]
