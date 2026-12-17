'use client';

import { Loader2, CheckCircle, XCircle } from 'lucide-react';
import { StatusBadge, type Tone } from '@/components/admin/ui';
import type { SourceStatus } from '@/types/source';

interface ProcessingStatusProps {
  status: SourceStatus;
  errorMessage?: string | null;
}

const statusConfig: Record<SourceStatus, { icon: React.ElementType; label: string; tone: Tone; spin?: boolean }> = {
  uploading: { icon: Loader2, label: 'Uploading', tone: 'warn', spin: true },
  processing: { icon: Loader2, label: 'Processing', tone: 'warn', spin: true },
  transcribing: { icon: Loader2, label: 'Transcribing', tone: 'warn', spin: true },
  indexed: { icon: CheckCircle, label: 'Indexed', tone: 'ok' },
  error: { icon: XCircle, label: 'Error', tone: 'bad' },
};

export function ProcessingStatus({ status, errorMessage }: ProcessingStatusProps) {
  const config = statusConfig[status];
  const Icon = config.icon;

  return (
    <div className="flex items-center gap-2">
      <StatusBadge tone={config.tone}>
        <Icon className={`w-3 h-3 ${config.spin ? 'animate-spin motion-reduce:animate-none' : ''}`} aria-hidden />
        <span>{config.label}</span>
      </StatusBadge>
      {status === 'error' && errorMessage && (
        <span className="text-sm text-destructive max-w-[200px] truncate" title={errorMessage}>
          {errorMessage}
        </span>
      )}
    </div>
  );
}
