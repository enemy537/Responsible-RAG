'use client';

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Pencil, Eye, EyeOff } from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { ProfileForm } from '@/components/profile/ProfileForm';
import { ConsentPanel } from '@/components/profile/ConsentPanel';
import { AuthGuard } from '@/components/AuthGuard';
import { Button } from '@/components/ui/button';
import { useProfileStore } from '@/stores/profileStore';
import { useConsentStore } from '@/stores/consentStore';
import {
  AGE_RANGE_OPTIONS,
  EDUCATION_OPTIONS,
  INDIGENOUS_OPTIONS,
  IMMIGRATION_OPTIONS,
  DISABILITY_OPTIONS,
} from '@/types/profile';

const COMFORT_LABELS: Record<number, string> = {
  1: 'Not comfortable',
  2: 'Slightly comfortable',
  3: 'Somewhat comfortable',
  4: 'Comfortable',
  5: 'Very comfortable',
};

function getOptionLabel(
  options: readonly { value: string; label: string }[],
  value: string | null | undefined
): string {
  if (!value) return 'Not specified';
  if (value === 'prefer_not_to_say') return 'Not specified';
  const opt = options.find((o) => o.value === value);
  return opt?.label ?? value;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-base text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-lg">{children}</dd>
    </div>
  );
}

export default function ProfilePage() {
  const { profile } = useProfileStore();
  const { profileMode } = useConsentStore();
  const [isEditing, setIsEditing] = useState(false);
  const [showIdentity, setShowIdentity] = useState(false);

  const isGeneralMode =
    profileMode === 'general' || profile?.profileMode === 'general';

  // General mode with no profile
  if (isGeneralMode && !profile) {
    return (
      <AuthGuard>
        <AppShell>
          <div className="space-y-3">
            <h1 className="font-display text-3xl font-bold">General mode</h1>
            <p className="text-lg">
              You&apos;re in General mode. No profile data is stored. If you&apos;d
              like personalized responses, you can switch to Full Profile mode from
              your{' '}
              <Link to="/settings" className="font-bold underline underline-offset-4">
                privacy settings
              </Link>
              .
            </p>
          </div>
        </AppShell>
      </AuthGuard>
    );
  }

  // Editing mode
  if (isEditing && profile) {
    return (
      <AuthGuard>
        <AppShell>
          <div className="space-y-8">
            <h1 className="font-display text-3xl font-bold">Edit profile</h1>
            <ProfileForm
              onSave={() => setIsEditing(false)}
              onCancel={() => setIsEditing(false)}
            />
          </div>
        </AppShell>
      </AuthGuard>
    );
  }

  return (
    <AuthGuard>
      <AppShell>
        <div className="space-y-10">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1">
              <h1 className="font-display text-3xl font-bold">
                {profile?.preferredName ?? 'User'}
              </h1>
              <p className="text-lg text-muted-foreground">
                {profile?.profileMode === 'full' ? 'Personalized' : 'General'} mode
              </p>
            </div>
            <Button
              variant="outline"
              className="gap-2"
              onClick={() => setIsEditing(true)}
            >
              <Pencil className="w-4 h-4" aria-hidden />
              Edit profile
            </Button>
          </div>

          <section aria-labelledby="personal-heading" className="space-y-4 border-t border-border pt-8">
            <h2 id="personal-heading" className="font-display text-xl font-bold">
              Personal information
            </h2>
            <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
              <Row label="Display name">{profile?.preferredName}</Row>
              <Row label="Age range">
                {getOptionLabel(AGE_RANGE_OPTIONS, profile?.ageRange)}
              </Row>
              <Row label="Primary language">
                {profile?.primaryLanguage ?? 'Not specified'}
              </Row>
              <Row label="Education level">
                {getOptionLabel(EDUCATION_OPTIONS, profile?.educationLevel)}
              </Row>
            </dl>
          </section>

          <section aria-labelledby="access-heading" className="space-y-4 border-t border-border pt-8">
            <h2 id="access-heading" className="font-display text-xl font-bold">
              Accessibility preferences
            </h2>
            <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
              <Row label="Accessibility needs">
                {profile?.disability && profile.disability.length > 0
                  ? profile.disability
                      .map((d) => {
                        if (d === 'prefer_not_to_say') return 'Not specified';
                        const opt = DISABILITY_OPTIONS.find((o) => o.value === d);
                        return opt?.label ?? d;
                      })
                      .join(', ')
                  : 'Not specified'}
              </Row>
              <Row label="AI comfort level">
                {profile?.literacyComfortAI
                  ? `${profile.literacyComfortAI}/5, ${COMFORT_LABELS[profile.literacyComfortAI]}`
                  : 'Not specified'}
              </Row>
            </dl>
          </section>

          <section aria-labelledby="identity-heading" className="space-y-4 border-t border-border pt-8">
            <div className="flex items-center justify-between gap-3">
              <h2 id="identity-heading" className="font-display text-xl font-bold">
                Identity information
              </h2>
              <Button
                variant="ghost"
                className="gap-2"
                onClick={() => setShowIdentity(!showIdentity)}
                aria-expanded={showIdentity}
                aria-controls="identity-fields"
              >
                {showIdentity ? (
                  <>
                    <EyeOff className="w-4 h-4" aria-hidden />
                    Hide
                  </>
                ) : (
                  <>
                    <Eye className="w-4 h-4" aria-hidden />
                    Show identity fields
                  </>
                )}
              </Button>
            </div>
            {showIdentity && (
              <dl
                id="identity-fields"
                className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2"
              >
                <Row label="Gender identity">
                  {profile?.genderIdentity && profile.genderIdentity.length > 0
                    ? profile.genderIdentity
                        .map((g) => (g === 'Prefer not to say' ? 'Not specified' : g))
                        .join(', ')
                    : 'Not specified'}
                </Row>
                <Row label="Pronouns">{profile?.pronouns ?? 'Not specified'}</Row>
                <Row label="Indigenous identity">
                  {getOptionLabel(INDIGENOUS_OPTIONS, profile?.indigenousIdentity)}
                </Row>
                <Row label="Immigration status">
                  {getOptionLabel(IMMIGRATION_OPTIONS, profile?.immigrationStatus)}
                </Row>
              </dl>
            )}
          </section>

          <div className="border-t border-border pt-8">
            <ConsentPanel />
          </div>
        </div>
      </AppShell>
    </AuthGuard>
  );
}
