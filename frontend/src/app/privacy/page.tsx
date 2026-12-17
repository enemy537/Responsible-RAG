import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { PublicPage } from '@/components/layout/PublicPage';

/**
 * Plain-language description of what the app stores and who can see it.
 * Every statement here mirrors the code: update it with the code it describes
 * (consent handling, history TTL, erasure, archive expiry, hosting regions).
 */
function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-border pt-6 mt-8 first:mt-0 first:border-0 first:pt-0">
      <h2 className="font-display text-xl font-bold">{title}</h2>
      <div className="mt-3 space-y-3 text-lg leading-relaxed max-w-[70ch]">{children}</div>
    </section>
  );
}

export default function PrivacyPage() {
  return (
    <PublicPage title="How your data is handled">
      <p className="text-lg leading-relaxed max-w-[70ch] text-muted-foreground">
        Responsible RAG is a university{' '}
        <Link to="/about" className="font-bold underline underline-offset-[3px]">
          research project
        </Link>
        . This page says, in plain words, what it
        keeps about you, who can see it, and how to remove it.
      </p>

      <div className="mt-10">
        <Section title="Your account">
          <p>
            We keep your email address and the name you give. If you sign in with Google, we receive your
            name and email from Google. If you use a password, we store only a one-way hash of it, never the
            password itself.
          </p>
        </Section>

        <Section title="Your profile and privacy mode">
          <p>
            In <strong>General mode</strong> no personal profile is stored or used. In{' '}
            <strong>Full profile mode</strong> you may fill in optional details, such as age range or
            preferred language, and answers are adapted to them. Every profile field is optional, and you
            can switch modes at any time in <Link to="/settings" className="font-bold underline underline-offset-[3px]">Settings</Link>.
          </p>
        </Section>

        <Section title="Your conversations">
          <p>
            If you agree to save your chat history, your questions and the answers are kept until you
            delete them. If you decline, conversations still work but are deleted automatically about one
            hour after they are written.
          </p>
          <p>
            Your questions are answered by AI models run by the project, either on the project's own
            computers or on Amazon Bedrock. Your questions are not used to train those models.
          </p>
        </Section>

        <Section title="Who can see what">
          <p>
            The project's research administrators can read questions and answers, including the sources
            used for each answer, to check that the assistant answers accurately and safely.
          </p>
          <p>
            Your <strong>research consent</strong> decides two further things: whether your conversations
            may be included, without your name or email, in data exported for research, and whether
            administrators see your optional profile details next to your questions. Research consent is
            off unless you turn it on, and you can change it at any time.
          </p>
        </Section>

        <Section title="Deleting your data">
          <p>
            You can delete a single conversation, or all of your data, from{' '}
            <Link to="/settings" className="font-bold underline underline-offset-[3px]">Settings</Link>.
            Deletion takes effect immediately in the app. Backup copies of conversations are removed
            within 30 days.
          </p>
        </Section>

        <Section title="Where your data is stored">
          <p>
            When the service runs on Amazon Web Services, your data is stored in the United States (Ohio
            region), and the step that ranks sources for your question runs in the Oregon region. When it
            runs on the project's own computers, your data stays on those computers.
          </p>
        </Section>

        <Section title="Questions">
          <p>
            If you have an account, you can ask about your data or this page through the{' '}
            <Link to="/feedback" className="font-bold underline underline-offset-[3px]">Feedback</Link> page,
            which the research team reads.
          </p>
        </Section>
      </div>
    </PublicPage>
  );
}
