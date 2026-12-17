'use client';

import { useState, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Check, Loader2, X } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { SourceTypeSelector } from '@/components/admin/SourceTypeSelector';
import { FileUploadZone } from '@/components/admin/FileUploadZone';
import { UrlInputCard } from '@/components/admin/UrlInputCard';
import { MetadataForm } from '@/components/admin/MetadataForm';
import { api, isAbortError, uploadSourceFile, type UploadProgress } from '@/lib/api';
import type { SourceType } from '@/types/source';
import type { SourceMetadataFormData } from '@/lib/schemas/source.schema';
import type { ExtractedMetadata } from '@/lib/utils/metadataExtractor';
import { cn } from '@/lib/utils';
import { KNOWLEDGE_BASES, KB_LABEL, KB_DESCRIPTION, parseKb, sourcesPath, type KnowledgeBase } from '@/lib/knowledgeBase';

type WizardStep = 'type' | 'upload' | 'metadata';

const steps: { key: WizardStep; label: string; number: number }[] = [
  { key: 'type', label: 'Source Type', number: 1 },
  { key: 'upload', label: 'Content', number: 2 },
  { key: 'metadata', label: 'Metadata', number: 3 },
];

const fileTypes: SourceType[] = ['pdf', 'text', 'audio'];

const PHASE_LABEL: Record<UploadProgress['phase'], string> = {
  hashing: 'Checking file…',
  uploading: 'Uploading…',
  completing: 'Finishing…',
};

/** Source fields in the snake_case shape the API stores. */
function toPayload(data: SourceMetadataFormData, sourceType: SourceType, kb: KnowledgeBase) {
  return {
    kb,
    title: data.title,
    source_type: sourceType,
    authors: data.authors,
    publication_date: data.publicationDate ?? null,
    publisher: data.publisher ?? null,
    url: data.url,
    doi: data.doi ?? null,
    language: data.language ?? null,
    description: data.description ?? null,
    tags: data.tags,
    content_sensitivity: data.contentSensitivity,
    internal_notes: data.internalNotes ?? null,
  };
}

export function AddSourceWizard() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [kb, setKb] = useState<KnowledgeBase>(() => parseKb(searchParams.get('kb')));
  const [currentStep, setCurrentStep] = useState<WizardStep>('type');
  const [selectedType, setSelectedType] = useState<SourceType | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [urlValue, setUrlValue] = useState('');
  const [fetchedMetadata, setFetchedMetadata] = useState<ExtractedMetadata | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const stepIndex = steps.findIndex((s) => s.key === currentStep);
  const isFileType = selectedType !== null && fileTypes.includes(selectedType);

  const handleTypeSelect = (type: SourceType) => {
    setSelectedType(type);
    setFile(null);
    setUrlValue('');
    setFetchedMetadata(null);
    setCurrentStep('upload');
  };

  const handleMetadataFetched = (url: string, metadata: ExtractedMetadata) => {
    setUrlValue(url);
    setFetchedMetadata(metadata);
  };

  const handleMetadataSubmit = useCallback(
    async (data: SourceMetadataFormData) => {
      if (!selectedType) return;
      const payload = toPayload(data, selectedType, kb);
      setSubmitting(true);
      try {
        if (isFileType) {
          if (!file) return;
          const controller = new AbortController();
          abortRef.current = controller;
          setProgress({ phase: 'hashing', fraction: 0 });
          await uploadSourceFile(file, {
            metadata: payload,
            onProgress: setProgress,
            signal: controller.signal,
          });
          toast.success('Uploaded. The file is being processed in the background.');
        } else {
          await api.uploads.addUrl(data.url, payload);
          toast.success('Webpage submitted for processing');
        }
        navigate(sourcesPath(kb));
      } catch (err) {
        if (isAbortError(err)) {
          toast.info('Upload cancelled');
        } else {
          toast.error(err instanceof Error ? err.message : 'Failed to save source');
        }
      } finally {
        abortRef.current = null;
        setProgress(null);
        setSubmitting(false);
      }
    },
    [selectedType, isFileType, file, kb, navigate],
  );

  const handleBack = () => {
    if (currentStep === 'upload') setCurrentStep('type');
    else if (currentStep === 'metadata') setCurrentStep('upload');
  };

  const metadataInitialData: Partial<SourceMetadataFormData> | undefined = isFileType
    ? { title: file?.name.replace(/\.[^.]+$/, '') }
    : fetchedMetadata || urlValue
      ? {
          title: fetchedMetadata?.title ?? undefined,
          authors: fetchedMetadata?.authors,
          publicationDate: fetchedMetadata?.publicationDate ?? undefined,
          publisher: fetchedMetadata?.publisher ?? undefined,
          description: fetchedMetadata?.description ?? undefined,
          language: fetchedMetadata?.language ?? undefined,
          url: urlValue,
        }
      : undefined;

  const canContinue = isFileType ? file !== null : urlValue !== '';

  return (
    <div className="space-y-8">
      {/* Step indicator: numbered trail posts */}
      <div className="border-b pb-3">
        <h1 className="font-display text-xl font-bold">Add source</h1>
        <p className="text-sm text-muted-foreground">Adding to: {KB_LABEL[kb]}</p>
      </div>
      <ol className="flex flex-wrap items-center gap-x-2 gap-y-2" aria-label="Steps">
        {steps.map((step, i) => {
          const isActive = step.key === currentStep;
          const isComplete = i < stepIndex;
          return (
            <li
              key={step.key}
              aria-current={isActive ? 'step' : undefined}
              className="flex items-center gap-2"
            >
              {i > 0 && <span aria-hidden className="h-px w-6 bg-border sm:w-12" />}
              <span
                aria-hidden
                className={cn(
                  'inline-flex h-7 min-w-7 items-start justify-center rounded-t-[0.9rem] rounded-b-[0.2rem] px-1.5 pt-1 font-display text-sm font-bold leading-none tabular-nums',
                  isActive || isComplete
                    ? 'bg-ochre text-ink'
                    : 'border border-dashed border-muted-foreground text-muted-foreground',
                )}
              >
                {step.number}
              </span>
              <span className={cn('text-base', isActive ? 'font-bold text-foreground' : 'text-muted-foreground')}>
                {step.label}
                {isComplete && <Check className="ml-1 inline h-4 w-4" aria-label="done" />}
              </span>
            </li>
          );
        })}
      </ol>

      {/* Step content */}
      <div>
        {currentStep === 'type' && (
          <div className="space-y-8">
            <fieldset className="space-y-2">
              <legend className="font-display text-lg font-bold">Knowledge base</legend>
              <div className="flex flex-col gap-2 sm:flex-row">
                {KNOWLEDGE_BASES.map((value) => (
                  <label
                    key={value}
                    className="flex min-h-11 flex-1 cursor-pointer items-start gap-3 rounded-md border bg-card px-3 py-2 has-[:checked]:border-primary has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring"
                  >
                    <input
                      type="radio"
                      name="kb"
                      value={value}
                      checked={kb === value}
                      onChange={() => setKb(value)}
                      className="mt-1.5 h-4 w-4 accent-[var(--primary)]"
                    />
                    <span>
                      <span className="block font-bold">{KB_LABEL[value]}</span>
                      <span className="block text-sm text-muted-foreground">{KB_DESCRIPTION[value]}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
            <SourceTypeSelector value={selectedType} onChange={handleTypeSelect} />
          </div>
        )}

        {currentStep === 'upload' && selectedType && (
          <div className="space-y-6">
            {isFileType ? (
              <FileUploadZone sourceType={selectedType} file={file} onFileChange={setFile} />
            ) : (
              <UrlInputCard onMetadataFetched={handleMetadataFetched} />
            )}
            <div className="flex justify-between">
              <Button variant="outline" onClick={handleBack}>
                ← Back
              </Button>
              <Button disabled={!canContinue} onClick={() => setCurrentStep('metadata')}>
                Continue to metadata →
              </Button>
            </div>
          </div>
        )}

        {currentStep === 'metadata' && selectedType && (
          <div className="space-y-6">
            <MetadataForm
              sourceType={selectedType}
              initialData={metadataInitialData}
              onSubmit={handleMetadataSubmit}
              disabled={submitting}
            />

            {progress && (
              <div className="space-y-2 rounded-lg border bg-card p-4" aria-live="polite">
                <div className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin motion-reduce:animate-none" />
                    {PHASE_LABEL[progress.phase]}
                  </span>
                  <span className="text-muted-foreground">
                    {Math.round(progress.fraction * 100)}%
                  </span>
                </div>
                <Progress value={progress.fraction * 100} className="h-1.5" />
                <Button variant="outline" size="sm" onClick={() => abortRef.current?.abort()}>
                  <X className="w-4 h-4 mr-1" /> Cancel upload
                </Button>
              </div>
            )}

            <div className="flex justify-start">
              <Button variant="outline" onClick={handleBack} disabled={submitting}>
                ← Back
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
