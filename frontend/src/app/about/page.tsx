import type { ReactNode } from 'react';
import { PublicPage } from '@/components/layout/PublicPage';

/**
 * Who runs the project: university, research group and funding.
 * Source: UCalgary News, "UCalgary teams receive funding to explore high-risk,
 * high-reward research" (Sept. 8, 2025). Only team members with a PhD are listed,
 * each linked to their University of Calgary profile.
 */
const PROFILE = 'https://profiles.ucalgary.ca/';

const TEAM: { name: string; role: string; unit: string; profile: string }[] = [
  {
    name: 'Dr. Mariana Bento',
    role: 'Principal investigator',
    unit: 'Department of Biomedical Engineering and Department of Electrical and Software Engineering, Schulich School of Engineering',
    profile: 'mariana-pinheiro-bento',
  },
  { name: 'Dr. Sarah Eaton', role: 'Co-applicant', unit: 'Werklund School of Education', profile: 'sarah-eaton' },
  { name: 'Dr. Marina Gavrilova', role: 'Co-applicant', unit: 'Faculty of Science', profile: 'marina-gavrilova' },
  { name: 'Dr. Ali Karimi', role: 'Co-applicant', unit: 'Faculty of Arts', profile: 'ali-karimi' },
  { name: 'Dr. Gideon Christian', role: 'Collaborator', unit: 'Faculty of Law', profile: 'gideon-christian' },
  {
    name: 'Dr. Ronnie de Souza Santos',
    role: 'Collaborator',
    unit: 'Schulich School of Engineering',
    profile: 'ronnie-de-souza-santos',
  },
  { name: 'Dr. Megan Delehanty', role: 'Collaborator', unit: 'Faculty of Arts', profile: 'megan-delehanty' },
];

const link = 'font-bold underline underline-offset-[3px]';

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-border pt-6 mt-8 first:mt-0 first:border-0 first:pt-0">
      <h2 className="font-display text-xl font-bold">{title}</h2>
      <div className="mt-3 space-y-3 text-lg leading-relaxed max-w-[70ch]">{children}</div>
    </section>
  );
}

export default function AboutPage() {
  return (
    <PublicPage title="About the project">
      <p className="text-lg leading-relaxed max-w-[70ch] text-muted-foreground">
        Responsible RAG answers questions about responsible AI from a curated library of Canadian
        academic sources, and cites the source of every claim. It is part of a research project at the
        University of Calgary, built by the AI2Lab.
      </p>

      <div className="mt-10">
        <Section title="University and lab">
          <p>
            The project is built by the{' '}
            <a href="https://uofc-ai2lab.github.io/" className={link}>
              AI2Lab
            </a>{' '}
            at the{' '}
            <a href="https://www.ucalgary.ca/" className={link}>
              University of Calgary
            </a>
            , in the Department of Biomedical Engineering, Schulich School of Engineering. It brings
            together researchers in engineering, computer science, education, law and philosophy, with
            international collaborators in Brazil and Switzerland.
          </p>
        </Section>

        <Section title="Funding">
          <p>
            The work is funded by the{' '}
            <a href="https://www.sshrc-crsh.gc.ca/funding-financement/nfrf-fnfr/index-eng.aspx" className={link}>
              New Frontiers in Research Fund
            </a>{' '}
            (NFRF), Exploration stream, through the project{' '}
            <em>Artificial Intelligence for Health Care: A Transdisciplinary Approach Towards Health Equity</em>.
            The project studies the fairness, trustworthiness and transparency of AI in health care, and
            builds open tools that help Canadians understand AI and their rights.
          </p>
        </Section>

        <Section title="Research team">
          <ul className="divide-y divide-border border-y border-border">
            {TEAM.map((member) => (
              <li key={member.profile} className="py-3">
                <a href={PROFILE + member.profile} className={link}>
                  {member.name}
                </a>
                <span className="text-muted-foreground">, {member.role}</span>
                <p className="text-base text-muted-foreground">{member.unit}</p>
              </li>
            ))}
          </ul>
          <p className="text-base text-muted-foreground">
            Names link to each member&apos;s University of Calgary profile.
          </p>
        </Section>
      </div>
    </PublicPage>
  );
}
