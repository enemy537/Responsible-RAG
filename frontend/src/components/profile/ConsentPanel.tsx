'use client';

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRightLeft } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { Label } from '@/components/ui/label';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { useConsentStore } from '@/stores/consentStore';
import { useProfileStore } from '@/stores/profileStore';
import { api } from '@/lib/api';
import { getModeSwitchConfirmation } from '@/lib/utils/privacyHelpers';
import { cn } from '@/lib/utils';

export function ConsentPanel() {
  const consentStore = useConsentStore();
  const profileStore = useProfileStore();

  const [showModeDialog, setShowModeDialog] = useState(false);

  const currentMode = consentStore.profileMode ?? 'general';
  const isFull = currentMode === 'full';
  const targetMode = isFull ? 'general' : 'full';
  const confirmation = getModeSwitchConfirmation(currentMode, targetMode);

  const handleModeSwitch = () => {
    if (targetMode === 'general') {
      // Switching to General — delete profile
      profileStore.setProfile(null);
      consentStore.setProfileMode('general');
    } else {
      // Switching to Full — just set mode, profile form will be needed
      consentStore.setProfileMode('full');
    }
    setShowModeDialog(false);
  };

  const handleChatHistoryChange = async (enabled: boolean) => {
    consentStore.setChatHistoryConsent(enabled);
    try {
      await api.profile.updateConsent({ chat_history_consent: enabled });
    } catch (err) {
      console.error('Failed to save chat history preference', err);
    }
  };

  return (
    <>
      <section aria-labelledby="consent-heading" className="space-y-5">
        <h2 id="consent-heading" className="font-display text-xl font-bold">
          Consent and mode
        </h2>

        <div>
          <p className="text-lg font-bold">{isFull ? 'Full Profile' : 'General'} mode</p>
          <p className="text-base text-muted-foreground">
            {isFull
              ? 'Personalized responses based on your profile.'
              : 'No personal data is stored or used.'}
          </p>
          <Button
            variant="outline"
            className="mt-3 gap-2"
            onClick={() => setShowModeDialog(true)}
          >
            <ArrowRightLeft className="w-4 h-4" aria-hidden />
            Switch to {isFull ? 'General' : 'Full Profile'} mode
          </Button>
        </div>

        <div className="flex items-start justify-between gap-4 border-t border-border pt-5">
          <div className="space-y-0.5">
            <Label htmlFor="research-consent" className="cursor-pointer text-lg font-bold">
              Research data sharing
            </Label>
            <p className="text-base text-muted-foreground">
              Allow anonymized conversation data to be used for research.
            </p>
          </div>
          <Switch
            id="research-consent"
            checked={consentStore.researchDataConsent}
            onCheckedChange={consentStore.setResearchDataConsent}
          />
        </div>

        <div className="flex items-start justify-between gap-4 border-t border-border pt-5">
          <div className="space-y-0.5">
            <Label htmlFor="chat-history-consent" className="cursor-pointer text-lg font-bold">
              Save chat history
            </Label>
            <p className="text-base text-muted-foreground">
              {consentStore.chatHistoryConsent
                ? 'Conversations are stored so you can revisit them.'
                : 'Conversations are kept for this session only, then discarded.'}
            </p>
          </div>
          <Switch
            id="chat-history-consent"
            checked={consentStore.chatHistoryConsent}
            onCheckedChange={handleChatHistoryChange}
          />
        </div>

        <p className="border-t border-border pt-5 text-base">
          <Link to="/settings" className="font-bold underline underline-offset-4">
            Change privacy and data settings
          </Link>
        </p>
      </section>

      {/* Mode switch confirmation dialog — NOT dismissible by clicking outside */}
      <AlertDialog
        open={showModeDialog}
        onOpenChange={(open) => {
          // Intentional friction: prevent closing by clicking outside
          if (!open) return;
          setShowModeDialog(true);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{confirmation.title}</AlertDialogTitle>
            <AlertDialogDescription>
              {confirmation.description}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel
              onClick={() => setShowModeDialog(false)}
              className="cursor-pointer"
            >
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={handleModeSwitch}
              className={cn(
                confirmation.isDestructive &&
                  'bg-destructive text-destructive-foreground hover:bg-destructive/90'
              )}
            >
              {confirmation.isDestructive
                ? 'Yes, switch to General'
                : 'Yes, switch to Full Profile'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
