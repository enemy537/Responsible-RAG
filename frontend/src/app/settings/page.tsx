'use client';

import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRightLeft, Trash2, AlertTriangle, Eye } from 'lucide-react';
import { format } from 'date-fns';
import { AppShell } from '@/components/layout/AppShell';
import { AuthGuard } from '@/components/AuthGuard';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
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
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog';
import { useConsentStore } from '@/stores/consentStore';
import { useProfileStore } from '@/stores/profileStore';
import { useChatStore } from '@/stores/chatStore';
import { useTheme } from '@/lib/themeProvider';
import { getModeSwitchConfirmation } from '@/lib/utils/privacyHelpers';
import { formatProfileForDisplay } from '@/lib/utils/privacyHelpers';
import { cn } from '@/lib/utils';

export default function SettingsPage() {
  const navigate = useNavigate();
  const consentStore = useConsentStore();
  const profileStore = useProfileStore();
  const chatStore = useChatStore();
  const { theme, toggleTheme } = useTheme();

  const [showModeDialog, setShowModeDialog] = useState(false);
  const [showViewDataDialog, setShowViewDataDialog] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [deleteConfirmation, setDeleteConfirmation] = useState('');
  const [deletingConvoId, setDeletingConvoId] = useState<string | null>(null);

  const currentMode = consentStore.profileMode ?? 'general';
  const isFull = currentMode === 'full';
  const targetMode = isFull ? 'general' : 'full';
  const confirmation = getModeSwitchConfirmation(currentMode, targetMode);

  const handleModeSwitch = () => {
    if (targetMode === 'general') {
      profileStore.setProfile(null);
      consentStore.setProfileMode('general');
    } else {
      consentStore.setProfileMode('full');
      // Redirect to onboarding profile form
      setShowModeDialog(false);
      navigate('/onboarding/profile');
      return;
    }
    setShowModeDialog(false);
  };

  const handleDeleteAllData = () => {
    if (deleteConfirmation !== 'DELETE') return;
    profileStore.reset();
    consentStore.reset();
    setDeleteConfirmation('');
    setShowDeleteDialog(false);
  };

  const handleDeleteConversation = (id: string) => {
    chatStore.removeConversation(id);
    setDeletingConvoId(null);
  };

  const profileJson =
    profileStore.profile
      ? formatProfileForDisplay(profileStore.profile as unknown as Record<string, unknown>)
      : 'No profile data stored.';

  return (
    <AuthGuard>
    <AppShell>
      <div className="space-y-10">
        <div className="space-y-2">
          <h1 className="font-display text-3xl font-bold">Privacy settings</h1>
          <p className="text-lg text-muted-foreground">
            Manage how your data is used and stored.
          </p>
        </div>

        <section aria-labelledby="appearance-heading" className="border-t border-border pt-8">
          <h2 id="appearance-heading" className="font-display text-xl font-bold">
            Appearance
          </h2>
          <div className="mt-4 flex items-center justify-between gap-4">
            <div>
              <Label htmlFor="settings-dark-mode" className="cursor-pointer text-lg font-bold">
                Dark mode
              </Label>
              <p className="text-base text-muted-foreground">
                Use a dark background. Applies on this device.
              </p>
            </div>
            <Switch
              id="settings-dark-mode"
              checked={theme === 'dark'}
              onCheckedChange={() => toggleTheme()}
            />
          </div>
        </section>

        <section aria-labelledby="mode-heading" className="border-t border-border pt-8">
          <h2 id="mode-heading" className="font-display text-xl font-bold">
            My privacy mode
          </h2>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0 flex-1 basis-64">
              <p className="text-lg font-bold">
                {isFull ? 'Full Profile mode' : 'General mode'}
              </p>
              <p className="text-base text-muted-foreground">
                {isFull
                  ? 'Your profile is used to personalize AI responses to your accessibility needs, language preferences, and communication style.'
                  : 'No personal information is stored about you. The AI will provide general responses without adaptation.'}
              </p>
            </div>
            <Button
              variant="outline"
              className="gap-2"
              onClick={() => setShowModeDialog(true)}
            >
              <ArrowRightLeft className="w-4 h-4" aria-hidden />
              Switch to {isFull ? 'General' : 'Full Profile'}
            </Button>
          </div>
        </section>

        <section aria-labelledby="consent-heading" className="border-t border-border pt-8">
          <h2 id="consent-heading" className="font-display text-xl font-bold">
            Data consent
          </h2>
          <div className="mt-4 flex items-start justify-between gap-4">
            <div className="flex-1">
              <Label
                htmlFor="settings-research-consent"
                className="cursor-pointer text-lg font-bold"
              >
                Research data sharing
              </Label>
              <p className="text-base text-muted-foreground">
                If enabled, anonymized snippets from your conversations may be used
                by researchers to study how AI systems can better serve diverse
                communities. Your identity is never revealed, and you can opt out at
                any time.
              </p>
            </div>
            <Switch
              id="settings-research-consent"
              checked={consentStore.researchDataConsent}
              onCheckedChange={consentStore.setResearchDataConsent}
            />
          </div>
        </section>

        <section aria-labelledby="data-heading" className="border-t border-border pt-8">
          <h2 id="data-heading" className="font-display text-xl font-bold">
            My data
          </h2>
          <div className="mt-4 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="min-w-0 flex-1 basis-64">
                <p className="text-lg font-bold">Stored information</p>
                <p className="text-base text-muted-foreground">
                  See what we have stored about you.
                </p>
              </div>
              <Button
                variant="outline"
                className="gap-2"
                onClick={() => setShowViewDataDialog(true)}
              >
                <Eye className="w-4 h-4" aria-hidden />
                View my data
              </Button>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="min-w-0 flex-1 basis-64">
                <p className="text-lg font-bold text-rust">Delete everything</p>
                <p className="text-base text-muted-foreground">
                  Permanently remove your profile, consent choices, and stored data.
                </p>
              </div>
              <Button
                variant="outline"
                className="gap-2 border-rust text-rust hover:bg-rust/10 hover:text-rust"
                onClick={() => setShowDeleteDialog(true)}
              >
                <Trash2 className="w-4 h-4" aria-hidden />
                Delete all my data
              </Button>
            </div>
          </div>
        </section>

        <section aria-labelledby="history-heading" className="border-t border-border pt-8">
          <h2 id="history-heading" className="font-display text-xl font-bold">
            Communications history
          </h2>
          <p className="mt-1 text-base text-muted-foreground">
            {consentStore.researchDataConsent
              ? 'Your past conversations are listed below. You can delete individual conversations.'
              : 'No conversation data is stored for your account.'}
          </p>
          <div className="mt-4">
            {consentStore.researchDataConsent ? (
              chatStore.conversations.length > 0 ? (
                <ul className="max-h-96 divide-y divide-border overflow-y-auto border-y border-border">
                  {chatStore.conversations.map((convo) => (
                    <li
                      key={convo.id}
                      className="flex items-center justify-between gap-3 py-3"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-lg">{convo.title}</p>
                        <p className="text-base text-muted-foreground">
                          {format(new Date(convo.createdAt), 'MMM d, yyyy')}
                          {' · '}
                          {convo.messageCount} message
                          {convo.messageCount !== 1 ? 's' : ''}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        className="h-11 w-11 shrink-0 text-muted-foreground hover:text-rust"
                        onClick={() => setDeletingConvoId(convo.id)}
                        aria-label={`Delete conversation ${convo.title}`}
                      >
                        <Trash2 className="w-4 h-4" aria-hidden />
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-lg">No conversations yet.</p>
              )
            ) : (
              <p className="text-base text-muted-foreground">
                Enable research data sharing above to manage conversation history.
              </p>
            )}
          </div>
        </section>
      </div>

      {/* ── Mode Switch Confirmation Dialog ───────────── */}
      <AlertDialog
        open={showModeDialog}
        onOpenChange={(open) => {
          if (!open) return; // intentional friction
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

      {/* ── View My Data Dialog ───────────────────────── */}
      <Dialog open={showViewDataDialog} onOpenChange={setShowViewDataDialog}>
        <DialogContent className="sm:max-w-lg max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Your Stored Data</DialogTitle>
            <DialogDescription>
              This is all the information we have stored about you, excluding
              internal identifiers.
            </DialogDescription>
          </DialogHeader>
          <pre className="text-base bg-muted rounded-md p-4 overflow-x-auto whitespace-pre-wrap break-words font-mono leading-relaxed">
            {profileJson}
          </pre>
        </DialogContent>
      </Dialog>

      {/* ── Delete All Data Dialog ────────────────────── */}
      <AlertDialog
        open={showDeleteDialog}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteConfirmation('');
          }
          setShowDeleteDialog(open);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-rust" />
              Delete all your data?
            </AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="space-y-3">
                <p>
                  This will permanently delete your profile, consent preferences,
                  and all stored data. This action cannot be undone.
                </p>
                <div className="bg-rust/10 border border-rust/40 rounded-md p-3">
                  <p className="text-base text-rust font-medium">
                    Please note: Deletion is processed with a 48-hour delay.
                    During this period, you can contact support to cancel the
                    request.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label
                    htmlFor="delete-confirm"
                    className="text-sm font-medium"
                  >
                    Type <strong>DELETE</strong> to confirm
                  </Label>
                  <Input
                    id="delete-confirm"
                    value={deleteConfirmation}
                    onChange={(e) => setDeleteConfirmation(e.target.value)}
                    placeholder="Type DELETE here"
                    className="font-mono"
                  />
                </div>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel
              onClick={() => {
                setDeleteConfirmation('');
                setShowDeleteDialog(false);
              }}
              className="cursor-pointer"
            >
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={handleDeleteAllData}
              disabled={deleteConfirmation !== 'DELETE'}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Delete all data
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* ── Delete Conversation Confirmation ──────────── */}
      <AlertDialog
        open={!!deletingConvoId}
        onOpenChange={(open) => {
          if (!open) setDeletingConvoId(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              This conversation and all its messages will be permanently deleted.
              This action cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="cursor-pointer">
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (deletingConvoId) {
                  handleDeleteConversation(deletingConvoId);
                }
              }}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </AppShell>
    </AuthGuard>
  );
}
