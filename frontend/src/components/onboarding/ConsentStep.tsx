'use client';

import { useState, useEffect } from 'react';
import { ChevronDown } from 'lucide-react';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Label } from '@/components/ui/label';
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible';
import { cn } from '@/lib/utils';
import { useConsentStore } from '@/stores/consentStore';
import type { ProfileMode } from '@/types/profile';

interface ConsentStepProps {
  onComplete: (complete: boolean) => void;
}

export function ConsentStep({ onComplete }: ConsentStepProps) {
  const profileMode = useConsentStore((s) => s.profileMode);
  const setProfileMode = useConsentStore((s) => s.setProfileMode);
  const researchDataConsent = useConsentStore((s) => s.researchDataConsent);
  const setResearchDataConsent = useConsentStore((s) => s.setResearchDataConsent);
  const chatHistoryConsent = useConsentStore((s) => s.chatHistoryConsent);
  const setChatHistoryConsent = useConsentStore((s) => s.setChatHistoryConsent);
  const [selectedMode, setSelectedMode] = useState<ProfileMode | null>(
    profileMode
  );
  const [researchConsent, setResearchConsent] = useState(
    researchDataConsent
  );
  const [saveHistory, setSaveHistory] = useState(chatHistoryConsent);
  const [fullLearnOpen, setFullLearnOpen] = useState(false);
  const [generalLearnOpen, setGeneralLearnOpen] = useState(false);

  // Update parent when selection changes
  useEffect(() => {
    const isComplete = selectedMode !== null;
    onComplete(isComplete);

    if (selectedMode) {
      setProfileMode(selectedMode);
    }
    setResearchDataConsent(researchConsent);
    setChatHistoryConsent(saveHistory);
  }, [
    selectedMode,
    researchConsent,
    saveHistory,
    setProfileMode,
    setResearchDataConsent,
    setChatHistoryConsent,
    onComplete,
  ]);

  const handleSelectMode = (mode: ProfileMode) => {
    setSelectedMode(mode);
  };

  const modes: {
    value: ProfileMode;
    title: string;
    description: string;
    more: string;
    open: boolean;
    setOpen: (o: boolean) => void;
  }[] = [
    {
      value: 'full',
      title: 'Personalize my experience',
      description:
        'I allow the system to store my profile and use it to adapt answers. I understand my communications may be recorded for research.',
      more: 'Your profile data (age range, language preferences, accessibility needs) is stored securely and used solely to tailor AI responses. Conversation history may be accessed by the research team in anonymized form. You can delete your data at any time from Settings.',
      open: fullLearnOpen,
      setOpen: setFullLearnOpen,
    },
    {
      value: 'general',
      title: 'I prefer privacy',
      description:
        'The system will not store personal information about me or adapt to my profile. I will be asked a few questions after each conversation instead.',
      more: 'No personal data is collected or stored. Instead, you may be asked optional feedback after each conversation. This helps improve the system without compromising your privacy.',
      open: generalLearnOpen,
      setOpen: setGeneralLearnOpen,
    },
  ];

  return (
    <div className="space-y-10 max-w-[70ch]">
      <div className="space-y-2">
        <h2 className="font-display text-3xl font-bold tracking-tight text-foreground">
          Your privacy matters
        </h2>
        <p className="text-foreground text-lg leading-relaxed">
          Choose how the system interacts with you. Both options give you access
          to the same AI assistant.
        </p>
      </div>

      {/* Two equal options as a radio list */}
      <fieldset className="space-y-3">
        <legend className="sr-only">How the system interacts with you</legend>
        <RadioGroup
          value={selectedMode ?? ''}
          onValueChange={(v) => handleSelectMode(v as ProfileMode)}
          className="gap-3"
        >
          {modes.map((m) => (
            <div
              key={m.value}
              className={cn(
                'rounded-[10px] border-2 bg-panel p-4',
                selectedMode === m.value ? 'border-ink' : 'border-border'
              )}
            >
              <div className="flex items-start gap-3">
                <RadioGroupItem
                  value={m.value}
                  id={`mode-${m.value}`}
                  className="mt-0.5"
                  aria-describedby={`mode-${m.value}-desc`}
                />
                <div className="flex-1">
                  <Label htmlFor={`mode-${m.value}`} className="cursor-pointer text-lg">
                    {m.title}
                  </Label>
                  <p id={`mode-${m.value}-desc`} className="mt-1 text-lg leading-relaxed text-foreground">
                    {m.description}
                  </p>
                  <Collapsible open={m.open} onOpenChange={m.setOpen}>
                    <CollapsibleTrigger asChild>
                      <button
                        type="button"
                        className="mt-2 inline-flex min-h-8 items-center gap-1 rounded text-base font-bold text-foreground underline"
                        aria-expanded={m.open}
                      >
                        Learn more
                        <ChevronDown
                          className={cn(
                            'size-5 transition-transform duration-200 motion-reduce:transition-none',
                            m.open && 'rotate-180'
                          )}
                          aria-hidden="true"
                        />
                      </button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="mt-2 text-lg leading-relaxed text-muted-foreground">
                      {m.more}
                    </CollapsibleContent>
                  </Collapsible>
                </div>
              </div>
            </div>
          ))}
        </RadioGroup>
      </fieldset>

      <YesNo
        name="research-consent"
        legend="Use my anonymized conversation data for research improvement"
        description="This data is always anonymized and never linked to your identity."
        value={researchConsent}
        onChange={setResearchConsent}
      />

      <YesNo
        name="chat-history-consent"
        legend="Save my conversations so I can revisit them"
        description="If you choose no, conversations are kept only for the current session and then discarded."
        value={saveHistory}
        onChange={setSaveHistory}
      />

      {/* Selection confirmation message */}
      {selectedMode && (
        <p className="text-lg text-foreground" role="status">
          {selectedMode === 'full'
            ? 'You selected personalized experience. Press Continue to set up your profile.'
            : 'You selected privacy mode. Press Continue to proceed.'}
        </p>
      )}
    </div>
  );
}

/** A yes/no consent choice with equal visual weight for both answers. */
function YesNo({
  name,
  legend,
  description,
  value,
  onChange,
}: {
  name: string;
  legend: string;
  description: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <fieldset className="space-y-2" aria-describedby={`${name}-desc`}>
      <legend className="text-lg font-bold leading-snug text-foreground">{legend}</legend>
      <p id={`${name}-desc`} className="text-lg text-muted-foreground">
        {description}
      </p>
      <RadioGroup
        value={value ? 'yes' : 'no'}
        onValueChange={(v) => onChange(v === 'yes')}
        className="flex gap-3 pt-1"
        aria-label={legend}
      >
        {(['yes', 'no'] as const).map((opt) => (
          <div
            key={opt}
            className={cn(
              'flex min-h-12 flex-1 items-center gap-3 rounded-[10px] border-2 bg-panel px-4',
              (value ? 'yes' : 'no') === opt ? 'border-ink' : 'border-border'
            )}
          >
            <RadioGroupItem value={opt} id={`${name}-${opt}`} />
            <Label htmlFor={`${name}-${opt}`} className="flex-1 cursor-pointer py-3 text-lg">
              {opt === 'yes' ? 'Yes' : 'No'}
            </Label>
          </div>
        ))}
      </RadioGroup>
    </fieldset>
  );
}
