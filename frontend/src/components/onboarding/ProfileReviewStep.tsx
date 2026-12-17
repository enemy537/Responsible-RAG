'use client';

import { useState } from 'react';
import { motion } from 'framer-motion';
import {
  Sparkles,
  User,
  Languages,
  GraduationCap,
  Heart,
  Users,
  Globe,
  Accessibility,
  BookOpen,
  FileText,
  MessageSquare,
  ChevronRight,
} from 'lucide-react';
import {
  Carousel,
  CarouselContent,
  CarouselItem,
  CarouselNext,
  CarouselPrevious,
} from '@/components/ui/carousel';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import type { GenerateProfileResponseDTO, AdaptationFieldDTO } from '@/lib/api';

interface ProfileReviewStepProps {
  result: GenerateProfileResponseDTO;
  onComplete: () => void;
}

/** Maps demographic field keys to icons and colours */
const FIELD_META: Record<
  string,
  { icon: typeof User; color: string; bg: string }
> = {
  sex_at_birth: { icon: Users, color: 'text-primary', bg: 'bg-muted' },
  gender: { icon: Heart, color: 'text-primary', bg: 'bg-muted' },
  age_group: { icon: User, color: 'text-primary', bg: 'bg-muted' },
  primary_language: { icon: Languages, color: 'text-primary', bg: 'bg-muted' },
  education_level: { icon: GraduationCap, color: 'text-primary', bg: 'bg-muted' },
  citizen_status: { icon: Globe, color: 'text-primary', bg: 'bg-muted' },
  indigenous_status: { icon: Users, color: 'text-primary', bg: 'bg-muted' },
  disability_status: { icon: Accessibility, color: 'text-primary', bg: 'bg-muted' },
};

function AdaptationSlide({ field }: { field: AdaptationFieldDTO }) {
  const meta = FIELD_META[field.field] ?? {
    icon: Sparkles,
    color: 'text-muted-foreground',
    bg: 'bg-muted',
  };
  const Icon = meta.icon;

  return (
    <div className="flex flex-col items-start px-4 py-6">
      <div
        className={cn(
          'w-16 h-16 rounded-[10px] flex items-center justify-center mb-4',
          meta.bg
        )}
      >
        <Icon className={cn('size-8', meta.color)} />
      </div>
      <h3 className="font-bold text-lg text-foreground mb-1">
        {field.label}
      </h3>
      <p className="text-base text-muted-foreground max-w-xs leading-relaxed">
        {field.value}
      </p>
      <div className="mt-4">
        {field.evidence_found ? (
          <Badge variant="secondary" className="gap-1 text-sm">
            <BookOpen className="size-4" />
            Research-backed
          </Badge>
        ) : (
          <Badge variant="outline" className="text-sm text-muted-foreground">
            Standard guidance
          </Badge>
        )}
      </div>
    </div>
  );
}

export function ProfileReviewStep({ result, onComplete }: ProfileReviewStepProps) {
  const [showPrompt, setShowPrompt] = useState(false);

  const hasAdaptations =
    result.adaptation_fields.length > 0;
  const hasSources = result.sources_used.length > 0;

  return (
    <div className="space-y-8">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-3"
      >
                <div className="space-y-1">
          <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Your personalisation is ready
          </h2>
          <p className="text-foreground text-lg max-w-[70ch]">
            We&apos;ve tailored the AI to adapt to your needs using{' '}
            {result.sources_used.length > 0
              ? `${result.sources_used.length} research sources`
              : 'standard best practices'}
            .
          </p>
        </div>
      </motion.div>

      {/* Carousel — personalisation dimensions */}
      {hasAdaptations && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15 }}
        >
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-bold text-base text-foreground flex items-center gap-2">
              <User className="size-5 text-primary" />
              How we personalise your experience
            </h3>
            <span className="text-sm text-muted-foreground">
              {result.fields_provided} dimension{result.fields_provided !== 1 ? 's' : ''}
            </span>
          </div>

          <Carousel
            opts={{
              align: 'start',
              loop: true,
            }}
            className="w-full max-w-sm mx-auto"
          >
            <CarouselContent>
              {result.adaptation_fields.map((field) => (
                <CarouselItem key={field.field}>
                  <AdaptationSlide field={field} />
                </CarouselItem>
              ))}
            </CarouselContent>
            <CarouselPrevious />
            <CarouselNext />
          </Carousel>
        </motion.div>
      )}

      {/* Sources used */}
      {hasSources && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="space-y-3"
        >
          <h3 className="font-bold text-base text-foreground flex items-center gap-2">
            <FileText className="size-5 text-primary" />
            Sources used to build your profile
          </h3>
          <div className="flex flex-wrap gap-2">
            {result.sources_used.map((title, idx) => (
              <Badge
                key={idx}
                variant="secondary"
                className="text-sm  max-w-full truncate"
              >
                {title}
              </Badge>
            ))}
          </div>
        </motion.div>
      )}

      {/* Generated prompt (collapsible) */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.45 }}
      >
        <button
          onClick={() => setShowPrompt(!showPrompt)}
          className="flex items-center gap-2 text-base text-foreground underline font-bold"
        >
          <MessageSquare className="size-5" />
          {showPrompt ? 'Hide' : 'Show'} generated profile prompt
          <ChevronRight
            className={cn(
              'size-5 transition-transform',
              showPrompt && 'rotate-90'
            )}
          />
        </button>

        {showPrompt && (
          <Card className="mt-3 bg-muted">
            <CardContent className="p-4">
              <pre className="text-sm text-muted-foreground whitespace-pre-wrap font-mono leading-relaxed max-h-80 overflow-y-auto">
                {result.prompt}
              </pre>
            </CardContent>
          </Card>
        )}
      </motion.div>

      <Separator />

      {/* Continue button */}
      <div>
        <Button
          size="lg"
          onClick={onComplete}
          className="gap-2"
        >
          <MessageSquare className="size-5" />
          Start chatting
        </Button>
        <p className="text-sm text-muted-foreground mt-3">
          You can review or change your preferences anytime in Settings.
        </p>
      </div>
    </div>
  );
}
