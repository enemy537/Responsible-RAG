'use client';

import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  Loader2,
  Search,
  Trash2,
  Shield,
  ShieldOff,
  Mail,
  Calendar,
  ChevronRight,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { AdminPageHeader, DefList, RuledTable, StatusBadge } from '@/components/admin/ui';
import {
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { api, type UserAdminDTO, type UserStatsDTO } from '@/lib/api';
import { format } from 'date-fns';

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserAdminDTO[]>([]);
  const [stats, setStats] = useState<UserStatsDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function loadUsers() {
    setError(null);
    try {
      const [usersData, statsData] = await Promise.all([
        api.users.list(search || undefined),
        api.users.stats(),
      ]);
      setUsers(usersData);
      setStats(statsData);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  // Debounced search
  useEffect(() => {
    if (!loading) {
      const timer = setTimeout(() => loadUsers(), 400);
      return () => clearTimeout(timer);
    }
  }, [search]);

  async function handleDelete() {
    if (!deleteId) return;
    setDeleting(true);
    try {
      await api.users.delete(deleteId);
      setUsers((prev) => prev.filter((u) => u.id !== deleteId));
      setDeleteId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete user');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <AdminGuard>
    <AdminShell>
      <div className="space-y-6">
        <AdminPageHeader title="Users" note="Registered users, profiles and activity" />

        {error && (
          <div className="text-center py-4">
            <p role="alert" className="text-sm text-destructive mb-2">{error}</p>
            <Button variant="outline" size="sm" onClick={loadUsers}>
              Retry
            </Button>
          </div>
        )}

        {stats && (
          <DefList
            className="max-w-xl"
            items={[
              ['Users', stats.total_users],
              ['Admins', stats.admin_users],
              ['With profiles', stats.users_with_profiles],
              ['Conversations', stats.total_conversations],
              ['Research consent', `${stats.research_data_consent} of ${stats.consent_granted} consented`],
            ]}
          />
        )}

        {/* Search */}
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
          <Input
            placeholder="Search by name or email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>

        {/* Loading */}
        {loading && (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
          </div>
        )}

        {/* Users table */}
        {!loading && !error && (
          <RuledTable label="Users">
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Email</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Verified</TableHead>
                  <TableHead>Profile</TableHead>
                  <TableHead>Consent</TableHead>
                  <TableHead>Conversations</TableHead>
                  <TableHead>Joined</TableHead>
                  <TableHead className="w-12"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={9} className="text-center text-muted-foreground py-8">
                      {search ? 'No users match your search' : 'No users registered yet'}
                    </TableCell>
                  </TableRow>
                )}
                {users.map((user) => (
                  <TableRow key={user.id}>
                    <TableCell>
                      <Link
                        to={`/admin/users/${user.id}`}
                        className="font-bold hover:underline underline-offset-2 flex items-center gap-1.5 rounded-sm"
                      >
                        {user.name || '—'}
                        <ChevronRight className="w-3.5 h-3.5 text-muted-foreground" />
                      </Link>
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      <span className="flex items-center gap-1.5">
                        <Mail className="w-3.5 h-3.5" />
                        {user.email}
                      </span>
                    </TableCell>
                    <TableCell>
                      {user.role === 'admin' ? (
                        <StatusBadge tone="warn"><Shield className="w-3 h-3" aria-hidden />Admin</StatusBadge>
                      ) : (
                        <StatusBadge><ShieldOff className="w-3 h-3" aria-hidden />User</StatusBadge>
                      )}
                    </TableCell>
                    <TableCell>
                      {user.verified ? (
                        <StatusBadge tone="ok">Verified</StatusBadge>
                      ) : (
                        <StatusBadge>Unverified</StatusBadge>
                      )}
                    </TableCell>
                    <TableCell>
                      {user.has_profile ? (
                        <StatusBadge>{user.profile_mode}</StatusBadge>
                      ) : (
                        <span className="text-muted-foreground text-sm">—</span>
                      )}
                    </TableCell>
                    <TableCell>
                      {user.research_data_consent ? (
                        <StatusBadge tone="ok">Shared</StatusBadge>
                      ) : user.has_consent ? (
                        <StatusBadge>No share</StatusBadge>
                      ) : (
                        <span className="text-muted-foreground text-sm">—</span>
                      )}
                    </TableCell>
                    <TableCell className="text-muted-foreground text-sm">
                      {user.conversation_count}
                    </TableCell>
                    <TableCell className="text-muted-foreground text-sm whitespace-nowrap">
                      <span className="flex items-center gap-1.5">
                        <Calendar className="w-3.5 h-3.5" />
                        {user.created_at ? format(new Date(user.created_at), 'MMM d, yyyy') : '—'}
                      </span>
                    </TableCell>
                    <TableCell>
                      <Dialog>
                        <DialogTrigger asChild>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="text-muted-foreground hover:text-destructive"
                            aria-label={`Delete ${user.name || user.email}`}
                            onClick={() => setDeleteId(user.id)}
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </DialogTrigger>
                        <DialogContent>
                          <DialogHeader>
                            <DialogTitle>Delete User</DialogTitle>
                            <DialogDescription>
                              This will permanently delete <strong>{user.name || user.email}</strong> and all
                              associated data — profile, consent preferences, conversations, and messages.
                              This action cannot be undone.
                            </DialogDescription>
                          </DialogHeader>
                          <DialogFooter>
                            <Button variant="outline" onClick={() => setDeleteId(null)}>
                              Cancel
                            </Button>
                            <Button
                              variant="destructive"
                              onClick={handleDelete}
                              disabled={deleting}
                            >
                              {deleting ? (
                                <><Loader2 className="w-4 h-4 mr-2 animate-spin" /> Deleting...</>
                              ) : (
                                'Delete User'
                              )}
                            </Button>
                          </DialogFooter>
                        </DialogContent>
                      </Dialog>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
          </RuledTable>
        )}
      </div>
    </AdminShell>
    </AdminGuard>
  );
}
