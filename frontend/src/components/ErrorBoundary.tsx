'use client';

import React from 'react';
import { Button } from '@/components/ui/button';
import { AlertTriangle } from 'lucide-react';

interface ErrorBoundaryProps {
  children: React.ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-dvh items-center justify-center bg-background p-6 text-foreground">
          <div role="alert" className="max-w-md space-y-4">
            <div className="flex items-center gap-3 text-rust">
              <AlertTriangle className="h-6 w-6 shrink-0" aria-hidden />
              <h1 className="font-display text-2xl font-bold">Something went wrong</h1>
            </div>
            <p className="text-lg">
              We encountered an unexpected error. Please try refreshing the page.
            </p>
            {this.state.error && (
              <details className="rounded-md border border-border bg-muted p-3 text-base text-muted-foreground">
                <summary className="cursor-pointer font-bold">Error details</summary>
                <pre className="mt-2 whitespace-pre-wrap">{this.state.error.message}</pre>
              </details>
            )}
            <Button
              className="bg-ochre text-ink hover:bg-[#E4B037]"
              onClick={() => {
                this.setState({ hasError: false, error: null });
                window.location.reload();
              }}
            >
              Refresh page
            </Button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
