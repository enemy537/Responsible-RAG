'use client';

import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  FileText,
  FileCode,
  Mic,
  Globe,
  Youtube,
  MoreHorizontal,
  Search,
  ArrowUpDown,
  ArrowUp,
  ArrowDown,
  Eye,
  Pencil,
  Trash2,
  Plus,
} from 'lucide-react';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/table';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Checkbox } from '@/components/ui/checkbox';
import { Badge } from '@/components/ui/badge';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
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
import { ProcessingStatus } from '@/components/admin/ProcessingStatus';
import type { Source, SourceType } from '@/types/source';
import { SOURCE_TYPE_CONFIG } from '@/types/source';
import { api, type SourceSortField } from '@/lib/api';
import { format } from 'date-fns';
import { toast } from 'sonner';

const typeIcons: Record<SourceType, React.ElementType> = {
  pdf: FileText,
  text: FileCode,
  audio: Mic,
  webpage: Globe,
  youtube: Youtube,
};

interface SourceTableProps {
  sources: Source[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
  pageSizeOptions?: number[];
  search: string;
  typeFilter: string;
  sortField: SourceSortField;
  sortDir: 'asc' | 'desc';
  onSearchChange: (value: string) => void;
  onTypeFilterChange: (value: string) => void;
  onSortChange: (field: SourceSortField) => void;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
  onRefresh?: () => void;
}

export function SourceTable({
  sources,
  total,
  page,
  pageSize,
  totalPages,
  pageSizeOptions = [10, 25, 50, 100],
  search,
  typeFilter,
  sortField,
  sortDir,
  onSearchChange,
  onTypeFilterChange,
  onSortChange,
  onPageChange,
  onPageSizeChange,
  onRefresh,
}: SourceTableProps) {
  const navigate = useNavigate();
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);

  // Sorting is handled server-side — these helpers only render state and
  // forward changes to the parent (which re-fetches from the API).
  const renderSortIcon = (field: SourceSortField) => {
    if (sortField !== field) return <ArrowUpDown className="w-3 h-3 ml-1 opacity-40" />;
    return sortDir === 'asc' ? (
      <ArrowUp className="w-3 h-3 ml-1" />
    ) : (
      <ArrowDown className="w-3 h-3 ml-1" />
    );
  };

  const allSelected =
    sources.length > 0 && sources.every((s) => selectedIds.has(s.id));
  const someSelected = sources.some((s) => selectedIds.has(s.id)) && !allSelected;

  const toggleAll = () => {
    if (allSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(sources.map((s) => s.id)));
    }
  };

  const toggleOne = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleBulkDelete = async () => {
    const ids = Array.from(selectedIds);
    try {
      await Promise.all(ids.map((id) => api.sources.delete(id)));
      toast.success(`Deleted ${ids.length} source(s)`);
      setSelectedIds(new Set());
      onRefresh?.();
    } catch (err) {
      toast.error('Failed to delete some sources');
    } finally {
      setDeleteDialogOpen(false);
    }
  };

  const handleDeleteSingle = async (id: string) => {
    try {
      await api.sources.delete(id);
      toast.success('Source deleted');
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      onRefresh?.();
    } catch (err) {
      toast.error('Failed to delete source');
    }
  };

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3">
        <div className="relative flex-1 w-full sm:max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
          <Input
            placeholder="Search by title or author..."
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            className="pl-9"
          />
        </div>
        <Select
          value={typeFilter}
          onValueChange={onTypeFilterChange}
        >
          <SelectTrigger className="w-full sm:w-[180px]">
            <SelectValue placeholder="All types" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All types</SelectItem>
            {Object.entries(SOURCE_TYPE_CONFIG).map(([key, cfg]) => (
              <SelectItem key={key} value={key}>
                {cfg.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {selectedIds.size > 0 && (
          <Button
            variant="destructive"
            size="sm"
            onClick={() => setDeleteDialogOpen(true)}
          >
            <Trash2 className="w-4 h-4 mr-1" />
            Delete {selectedIds.size}
          </Button>
        )}
      </div>

      {/* Table */}
      {sources.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 text-center">
          <div className="w-16 h-16 rounded-full bg-muted flex items-center justify-center mb-4">
            <FileText className="w-8 h-8 text-muted-foreground" />
          </div>
          <h3 className="text-lg font-semibold mb-1">No sources found</h3>
          <p className="text-sm text-muted-foreground mb-4">
            {search || typeFilter !== 'all'
              ? 'Try adjusting your filters or search terms.'
              : 'Start building your knowledge base by adding your first source.'}
          </p>
          {!search && typeFilter === 'all' && (
            <Button asChild>
              <Link to="/admin/sources/new">
                <Plus className="w-4 h-4 mr-2" />
                Add your first source
              </Link>
            </Button>
          )}
        </div>
      ) : (
        <>
          <div className="rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-10">
                    <Checkbox
                      checked={allSelected}
                      ref={(el) => {
                        if (el) {
                          (el as unknown as HTMLButtonElement).dataset.state = someSelected
                            ? 'indeterminate'
                            : allSelected
                              ? 'checked'
                              : 'unchecked';
                        }
                      }}
                      onCheckedChange={toggleAll}
                      aria-label="Select all"
                    />
                  </TableHead>
                  <TableHead>
                    <button
                      className="flex items-center gap-0.5 hover:text-foreground transition-colors"
                      onClick={() => onSortChange('title')}
                    >
                      Title {renderSortIcon('title')}
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      className="flex items-center gap-0.5 hover:text-foreground transition-colors"
                      onClick={() => onSortChange('source_type')}
                    >
                      Type {renderSortIcon('source_type')}
                    </button>
                  </TableHead>
                  <TableHead className="hidden md:table-cell">Authors</TableHead>
                  <TableHead className="hidden lg:table-cell">
                    <button
                      className="flex items-center gap-0.5 hover:text-foreground transition-colors"
                      onClick={() => onSortChange('publication_date')}
                    >
                      Published {renderSortIcon('publication_date')}
                    </button>
                  </TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="hidden lg:table-cell">Chunks</TableHead>
                  <TableHead className="w-10" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {sources.map((source) => {
                  const TypeIcon = typeIcons[source.type];
                  const typeConfig = SOURCE_TYPE_CONFIG[source.type];
                  return (
                    <TableRow
                      key={source.id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/admin/sources/${source.id}`)}
                    >
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <Checkbox
                          checked={selectedIds.has(source.id)}
                          onCheckedChange={() => toggleOne(source.id)}
                          aria-label={`Select ${source.title}`}
                        />
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2 min-w-0">
                          <TypeIcon className={`w-4 h-4 flex-shrink-0 ${typeConfig.color}`} />
                          <span className="font-medium truncate max-w-[200px] lg:max-w-[300px]">
                            {source.title}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary" className="text-xs">
                          {typeConfig.label}
                        </Badge>
                      </TableCell>
                      <TableCell className="hidden md:table-cell">
                        <span className="text-sm text-muted-foreground truncate max-w-[180px] block">
                          {source.authors.join(', ')}
                        </span>
                      </TableCell>
                      <TableCell className="hidden lg:table-cell text-sm text-muted-foreground">
                        {source.publicationDate
                          ? format(new Date(source.publicationDate), 'MMM d, yyyy')
                          : '—'}
                      </TableCell>
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <ProcessingStatus
                          status={source.status}
                          errorMessage={source.errorMessage}
                        />
                      </TableCell>
                      <TableCell className="hidden lg:table-cell text-sm text-muted-foreground">
                        {source.chunkCount}
                      </TableCell>
                      <TableCell onClick={(e) => e.stopPropagation()}>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button variant="ghost" size="icon" className="h-8 w-8">
                              <MoreHorizontal className="w-4 h-4" />
                              <span className="sr-only">Actions</span>
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem
                              onClick={() => navigate(`/admin/sources/${source.id}`)}
                            >
                              <Eye className="w-4 h-4 mr-2" /> View
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              onClick={() => navigate(`/admin/sources/${source.id}`)}
                            >
                              <Pencil className="w-4 h-4 mr-2" /> Edit
                            </DropdownMenuItem>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              className="text-destructive focus:text-destructive"
                              onClick={() => handleDeleteSingle(source.id)}
                            >
                              <Trash2 className="w-4 h-4 mr-2" /> Delete
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>

          {/* Pagination */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              Showing {total === 0 ? 0 : (page - 1) * pageSize + 1}–
              {Math.min(page * pageSize, total)} of {total} sources
            </p>
            <div className="flex items-center gap-2">
              <Select
                value={String(pageSize)}
                onValueChange={(v) => onPageSizeChange(Number(v))}
              >
                <SelectTrigger className="w-[130px]" aria-label="Rows per page">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {pageSizeOptions.map((n) => (
                    <SelectItem key={n} value={String(n)}>
                      {n} per page
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => onPageChange(page - 1)}
              >
                Previous
              </Button>
              <span className="text-sm text-muted-foreground">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => onPageChange(page + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </>
      )}

      {/* Bulk delete dialog */}
      <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete {selectedIds.size} source(s)?</AlertDialogTitle>
            <AlertDialogDescription>
              This will permanently remove the selected sources from the knowledge base.
              This action cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handleBulkDelete} className="bg-destructive text-white hover:bg-destructive/90">
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
