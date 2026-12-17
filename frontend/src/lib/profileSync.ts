/**
 * The profile and consent stores are a local cache of the server's record
 * (DynamoDB ``users.profile`` / ``users.consent``): load them on sign-in and
 * write profile edits back, so they survive logout and other devices.
 */
import { api } from '@/lib/api';
import type { ConsentDTO, ProfileDTO, ProfileUpdateDTO } from '@/lib/api/types/profile';
import { useConsentStore } from '@/stores/consentStore';
import { useProfileStore } from '@/stores/profileStore';
import type { ProfileMode, UserProfile } from '@/types/profile';

/** Store profile -> API payload. */
export function profileToDTO(profile: UserProfile): ProfileUpdateDTO {
  return {
    preferred_name: profile.preferredName,
    age_range: profile.ageRange,
    gender_identity: profile.genderIdentity,
    pronouns: profile.pronouns,
    primary_language: profile.primaryLanguage,
    disability: profile.disability,
    immigration_status: profile.immigrationStatus,
    indigenous_identity: profile.indigenousIdentity,
    education_level: profile.educationLevel,
    literacy_comfort_ai: profile.literacyComfortAI,
    profile_mode: profile.profileMode,
  };
}

/** API record -> store profile. */
export function profileFromDTO(dto: ProfileDTO): UserProfile {
  return {
    id: dto.id,
    userId: dto.user_id,
    preferredName: dto.preferred_name ?? '',
    ageRange: dto.age_range as UserProfile['ageRange'],
    genderIdentity: dto.gender_identity ?? [],
    pronouns: dto.pronouns,
    primaryLanguage: dto.primary_language,
    disability: (dto.disability ?? []) as UserProfile['disability'],
    immigrationStatus: dto.immigration_status as UserProfile['immigrationStatus'],
    indigenousIdentity: dto.indigenous_identity as UserProfile['indigenousIdentity'],
    educationLevel: dto.education_level as UserProfile['educationLevel'],
    literacyComfortAI: dto.literacy_comfort_ai ?? 3,
    profileMode: (dto.profile_mode === 'general' ? 'general' : 'full') as ProfileMode,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

function applyConsent(dto: ConsentDTO) {
  const consent = useConsentStore.getState();
  if (dto.profile_mode === 'full' || dto.profile_mode === 'general') consent.setProfileMode(dto.profile_mode);
  consent.setResearchDataConsent(dto.research_data_consent);
  consent.setChatHistoryConsent(dto.chat_history_consent);
  consent.setHasConsented(dto.has_consented);
}

/** Forget the cached profile and consent (another user, or nobody, is signed in). */
export function clearProfileCache() {
  useProfileStore.getState().reset();
  useConsentStore.getState().reset();
}

/** Replace the cached profile and consent with the server's (a missing record stays empty). */
export async function loadProfileFromServer() {
  const [profile, consent] = await Promise.allSettled([api.profile.get(), api.profile.getConsent()]);
  if (profile.status === 'fulfilled') useProfileStore.getState().setProfile(profileFromDTO(profile.value));
  if (consent.status === 'fulfilled') applyConsent(consent.value);
}
