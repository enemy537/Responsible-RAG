'use client';

import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  ArrowLeft,
  Pencil,
  Trash2,
  FileText,
  FileCode,
  Mic,
  Globe,
  Youtube,
  ExternalLink,
  Play,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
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
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { MetadataForm } from '@/components/admin/MetadataForm';
import { ProcessingStatus } from '@/components/admin/ProcessingStatus';
import { api, type SourceResponseDTO } from '@/lib/api';
import { SOURCE_TYPE_CONFIG, type SourceType } from '@/types/source';
import { cn } from '@/lib/utils';
import { KB_LABEL, sourcesPath } from '@/lib/knowledgeBase';

const typeIcons: Record<SourceType, React.ElementType> = {
  pdf: FileText,
  text: FileCode,
  audio: Mic,
  webpage: Globe,
  youtube: Youtube,
};

const IN_PROGRESS = ['uploading', 'processing', 'transcribing'];

function formatBytes(n: number): string {
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(2)} GB`;
  if (n >= 1024 ** 2) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

export default function SourceDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const id = params.id as string;
  const [source, setSource] = useState<SourceResponseDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [editMode, setEditMode] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const data = await api.sources.get(id);
        setSource(data);
      } catch {
        setSource(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [id]);

  // Refresh the status while the source is still being ingested.
  const inProgress = source !== null && IN_PROGRESS.includes(source.status);
  useEffect(() => {
    if (!inProgress) return;
    const t = setInterval(() => {
      api.sources.get(id).then(setSource).catch(() => undefined);
    }, 3000);
    return () => clearInterval(t);
  }, [inProgress, id]);

  const handleDelete = async () => {
    try {
      await api.sources.delete(id);
      navigate(sourcesPath(source?.kb ?? 'rag'));
    } catch {
      // stay on page
    }
  };

  const handleUpdate = async (data: Record<string, unknown>) => {
    try {
      const updated = await api.sources.update(id, data as any);
      setSource(updated);
      setEditMode(false);
    } catch {
      // handle error
    }
  };

  if (loading) {
    return (
      <AdminGuard>
      <AdminShell>
        <div className="flex items-center justify-center py-12">
          <p className="text-sm text-muted-foreground">Loading…</p>
        </div>
      </AdminShell>
      </AdminGuard>
    );
  }

  if (!source) {
    return (
      <AdminGuard>
      <AdminShell>
        <div className="flex flex-col items-center justify-center min-h-[50vh] text-center">
          <div className="w-16 h-16 rounded-full bg-muted flex items-center justify-center mb-4">
            <FileText className="w-8 h-8 text-muted-foreground" />
          </div>
          <h2 className="text-xl font-semibold mb-2">Source not found</h2>
          <p className="text-sm text-muted-foreground mb-4">
            The source you&apos;re looking for doesn&apos;t exist or has been removed.
          </p>
          <Button asChild variant="outline">
            <Link to="/admin/sources">
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back to Sources
            </Link>
          </Button>
        </div>
      </AdminShell>
      </AdminGuard>
    );
  }

  const sourceType = source.source_type as SourceType;
  const TypeIcon = typeIcons[sourceType];
  const typeConfig = SOURCE_TYPE_CONFIG[sourceType];

  const metadataItems = [
    { label: 'Original file', value: source.original_filename || '—' },
    { label: 'Size', value: source.size_bytes != null ? formatBytes(source.size_bytes) : '—' },
    { label: 'SHA-256', value: source.sha256 || '—' },
    { label: 'Title', value: source.title },
    { label: 'Type', value: typeConfig.label },
    { label: 'Authors', value: source.authors.join(', ') },
    { label: 'Publication Date', value: source.publication_date || '—' },
    { label: 'Publisher', value: source.publisher || '—' },
    { label: 'URL', value: source.url || '—' },
    { label: 'DOI', value: source.doi || '—' },
    { label: 'Language', value: source.language?.toUpperCase() || '—' },
    { label: 'Description', value: source.description || '—' },
    { label: 'Tags', value: source.tags.length > 0 ? source.tags.join(', ') : '—' },
    {
      label: 'Sensitivity',
      value: source.content_sensitivity.charAt(0).toUpperCase() + source.content_sensitivity.slice(1),
    },
    { label: 'Internal Notes', value: source.internal_notes || '—' },
    { label: 'Chunks', value: String(source.chunk_count) },
  ];

  return (
    <AdminGuard>
    <AdminShell>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <Button variant="ghost" size="icon" className="flex-shrink-0" asChild>
              <Link to={sourcesPath(source.kb)} aria-label="Back to sources">
                <ArrowLeft className="w-5 h-5" />
              </Link>
            </Button>
            <div>
              <div className="flex items-center gap-2 mb-1">
                <TypeIcon className={`w-5 h-5 ${typeConfig.color}`} />
                <Badge variant="secondary" className="text-xs">
                  {typeConfig.label}
                </Badge>
              </div>
              <h1 className="text-xl font-bold font-display">{source.title}</h1>
            </div>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <Button variant="outline" onClick={() => setEditMode(!editMode)}>
              <Pencil className="w-4 h-4 mr-2" />
              {editMode ? 'Cancel' : 'Edit'}
            </Button>
            <Button variant="destructive" onClick={() => setDeleteDialogOpen(true)}>
              <Trash2 className="w-4 h-4 mr-2" />
              Delete
            </Button>
          </div>
        </div>

        {/* Status bar */}
        <div className="flex items-center gap-4">
          <ProcessingStatus
            status={source.status as any}
            errorMessage={source.error_message}
          />
          <span className="text-sm text-muted-foreground">{KB_LABEL[source.kb ?? 'rag']}</span>
          <span className="text-xs text-muted-foreground">
            {source.chunk_count} chunk{source.chunk_count !== 1 ? 's' : ''}
          </span>
        </div>

        {/* Edit mode */}
        {editMode ? (
          <MetadataForm
            sourceType={sourceType}
            initialData={{
              title: source.title,
              authors: source.authors,
              publicationDate: source.publication_date,
              publisher: source.publisher,
              url: source.url,
              doi: source.doi,
              language: source.language,
              description: source.description,
              tags: source.tags,
              contentSensitivity: source.content_sensitivity as any,
              internalNotes: source.internal_notes,
            } as any}
            onSubmit={(data: any) => handleUpdate(data)}
          />
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Source preview */}
            <div className="lg:col-span-1">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Preview</CardTitle>
                </CardHeader>
                <CardContent>
                  {sourceType === 'pdf' && (
                    <div className="aspect-[3/4] rounded-lg border bg-muted flex flex-col items-center justify-center p-4 text-center">
                      <FileText className="w-12 h-12 text-red-400 mb-3" />
                      <p className="text-sm font-medium">PDF Preview</p>
                      <p className="text-xs text-muted-foreground mt-1">
                        Document preview would render here
                      </p>
                    </div>
                  )}
                  {sourceType === 'text' && (
                    <div className="rounded-lg border bg-muted p-4 font-mono text-xs text-muted-foreground space-y-1 max-h-64 overflow-y-auto">
                      <p>{'{ Markdown / Text content preview }'}</p>
                      <p className="text-foreground/60"># {source.title}</p>
                      <p className="text-foreground/40">
                        Content preview would render here with syntax highlighting...
                      </p>
                    </div>
                  )}
                  {sourceType === 'audio' && (
                    <div className="rounded-lg border bg-muted p-6 flex flex-col items-center gap-4">
                      <div className="w-16 h-16 rounded-full bg-purple-100 flex items-center justify-center">
                        <Play className="w-8 h-8 text-purple-600 ml-1" />
                      </div>
                      <div className="w-full h-2 bg-purple-100 rounded-full">
                        <div className="w-1/3 h-full bg-purple-500 rounded-full" />
                      </div>
                      <p className="text-xs text-muted-foreground">Audio player placeholder</p>
                    </div>
                  )}
                  {(sourceType === 'webpage' || sourceType === 'youtube') && source.url && (
                    <div className="rounded-lg border bg-muted p-4 text-center">
                      <Globe className="w-10 h-10 text-green-400 mx-auto mb-3" />
                      <p className="text-sm font-medium mb-2">Original page</p>
                      <a
                        href={source.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
                      >
                        <ExternalLink className="w-3 h-3" />
                        Open in new tab
                      </a>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Metadata */}
            <div className="lg:col-span-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Metadata</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-4">
                    {metadataItems.map((item) => (
                      <div
                        key={item.label}
                        className={cn(
                          'space-y-1',
                          item.label === 'Description' || item.label === 'Internal Notes'
                            ? 'sm:col-span-2'
                            : ''
                        )}
                      >
                        <dt className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                          {item.label}
                        </dt>
                        <dd className="text-sm">
                          {item.label === 'Tags' && source.tags.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {source.tags.map((tag) => (
                                <Badge key={tag} variant="secondary" className="text-xs">
                                  {tag}
                                </Badge>
                              ))}
                            </div>
                          ) : item.label === 'Sensitivity' ? (
                            <Badge
                              variant="outline"
                              className={
                                source.content_sensitivity === 'high'
                                  ? 'bg-rose-50 text-rose-700 border-rose-200'
                                  : source.content_sensitivity === 'medium'
                                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                                    : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              }
                            >
                              {item.value}
                            </Badge>
                          ) : item.label === 'URL' && source.url ? (
                            <a
                              href={source.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-primary hover:underline inline-flex items-center gap-1"
                            >
                              {source.url} <ExternalLink className="w-3 h-3" />
                            </a>
                          ) : item.label === 'SHA-256' ? (
                            <span className="font-mono text-xs break-all">{item.value}</span>
                          ) : (
                            <span>{item.value}</span>
                          )}
                        </dd>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </div>
        )}

        {/* Delete confirmation dialog */}
        <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Delete this source?</AlertDialogTitle>
              <AlertDialogDescription>
                This will remove &ldquo;{source.title}&rdquo; from the knowledge base. This cannot
                be undone.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancel</AlertDialogCancel>
              <AlertDialogAction
                onClick={handleDelete}
                className="bg-destructive text-white hover:bg-destructive/90"
              >
                Delete
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </AdminShell>
    </AdminGuard>
  );
}
