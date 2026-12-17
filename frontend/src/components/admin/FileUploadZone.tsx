'use client';

import { useState } from 'react';
import { Upload, X, FileText, FileCode, Mic, AlertCircle } from 'lucide-react';
import { useDropzone } from 'react-dropzone';
import { Button } from '@/components/ui/button';
import type { SourceType } from '@/types/source';
import { SOURCE_TYPE_CONFIG } from '@/types/source';

const typeIcons: Record<string, React.ElementType> = {
  pdf: FileText,
  text: FileCode,
  audio: Mic,
};

// Per-source-type file size limits. The API enforces its own maximum too.
const SIZE_LIMITS: Record<string, number> = {
  pdf: 100 * 1024 * 1024,
  audio: 2 * 1024 * 1024 * 1024,
  text: 15 * 1024 * 1024,
};
const DEFAULT_SIZE_LIMIT = 50 * 1024 * 1024;

function formatSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
}

interface FileUploadZoneProps {
  sourceType: SourceType;
  file: File | null;
  /** Called with the picked file, or null when it is removed. Nothing is uploaded yet. */
  onFileChange: (file: File | null) => void;
}

/**
 * Picks one file. The upload itself starts after the metadata step, because
 * the upload API takes the metadata when it creates the source.
 */
export function FileUploadZone({ sourceType, file, onFileChange }: FileUploadZoneProps) {
  const [error, setError] = useState<string | null>(null);
  const config = SOURCE_TYPE_CONFIG[sourceType];
  const maxSize = SIZE_LIMITS[sourceType] ?? DEFAULT_SIZE_LIMIT;
  const accept = config.acceptTypes
    ? Object.fromEntries(config.acceptTypes.split(',').map((ext) => [ext.trim(), []]))
    : undefined;

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    accept,
    maxSize,
    multiple: false,
    onDrop: (accepted, rejected) => {
      setError(null);
      if (rejected.length > 0) {
        setError(rejected[0]?.errors[0]?.message || 'That file was rejected.');
        return;
      }
      onFileChange(accepted[0] ?? null);
    },
  });

  const FileIcon = typeIcons[sourceType] || FileText;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold font-display">Choose a file</h2>
        <p className="text-sm text-muted-foreground mt-1">
          Drag and drop a {config.label.toLowerCase()}, or browse to select it.
          {sourceType === 'audio' &&
            ' Download videos yourself (for example from YouTube) and upload the file here.'}
        </p>
      </div>

      <div
        {...getRootProps()}
        className={`relative border-2 border-dashed rounded-xl p-8 text-center transition-colors cursor-pointer ${
          isDragActive
            ? 'border-primary bg-primary/5'
            : 'border-muted-foreground/25 hover:border-primary/50 hover:bg-muted/30'
        }`}
      >
        <input {...getInputProps()} />
        <div className="flex flex-col items-center gap-3">
          <div className="w-16 h-16 rounded-full bg-muted flex items-center justify-center">
            <Upload className="w-8 h-8 text-muted-foreground" />
          </div>
          {isDragActive ? (
            <p className="text-lg font-medium text-primary">Drop the file here...</p>
          ) : (
            <>
              <p className="text-lg font-medium">Drag & drop a file here</p>
              <p className="text-sm text-muted-foreground">or</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={(e) => {
                  e.stopPropagation();
                  open();
                }}
              >
                Browse files
              </Button>
            </>
          )}
          <p className="text-xs text-muted-foreground mt-2">
            Accepted: {config.acceptTypes || 'Any file'} • Maximum size: {formatSize(maxSize)}
          </p>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 p-3 bg-destructive/10 text-destructive rounded-lg text-sm">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {file && (
        <div className="flex items-center gap-3 p-3 rounded-lg border bg-card">
          <FileIcon className="w-5 h-5 text-muted-foreground flex-shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{file.name}</p>
            <p className="text-xs text-muted-foreground">{formatSize(file.size)}</p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={() => onFileChange(null)}
            aria-label="Remove file"
          >
            <X className="w-4 h-4" />
          </Button>
        </div>
      )}
    </div>
  );
}
