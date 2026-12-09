import { useState, type ReactNode } from "react";

type LandingPageProps = {
  onOpenApp: () => void;
};

type SampleRating = "Favourable" | "Mixed" | "Insufficient evidence";

type Deliverable = {
  step: string;
  tag: string;
  title: string;
  text: string;
};

const deliverables: Deliverable[] = [
  {
    step: "01",
    tag: "Market baselines",
    title: "Market size and growth",
    text: "Figures carry their base year, currency, regional scope, and primary source so estimates can be compared honestly.",
  },
  {
    step: "02",
    tag: "Competitor audit",
    title: "Competitors and pricing",
    text: "Direct and adjacent products organized side by side with published pricing, positioning, and source links.",
  },
  {
    step: "03",
    tag: "Feasibility rubric",
    title: "Seven-dimension rating",
    text: "Deterministic ratings across market size, competition, pricing, demand, differentiation, market access, and evidence confidence.",
  },
  {
    step: "04",
    tag: "Explicit uncertainty",
    title: "Gaps shown instead of guesses",
    text: "When public evidence is missing or sources disagree, the report records the gap instead of inventing a number.",
  },
  {
    step: "05",
    tag: "Run snapshots",
    title: "Immutable run history",
    text: "Every run stores its confirmed market definition, retrieved sources, verified claims, and PDF export in one snapshot.",
  },
];

const pillars = [
  {
    index: "01",
    title: "Verified excerpts only",
    text: "Every extracted claim is checked against the stored source text with character offsets and assigned an evidence grade from A to C.",
  },
  {
    index: "02",
    title: "No fabricated figures",
    text: "Unverified claims are flagged as unsupported and excluded from ratings. Missing dimensions stay marked as insufficient evidence.",
  },
  {
    index: "03",
    title: "Deterministic scoring",
    text: "Language models help plan queries and extract candidate facts, while verification, grading, and overall roll-up follow documented rules.",
  },
];

const sampleDimensions: Array<{
  name: string;
  rating: SampleRating;
  claims: number;
  grade: string;
}> = [
  { name: "Market size and growth", rating: "Favourable", claims: 8, grade: "Grade A" },
  { name: "Competitive intensity", rating: "Mixed", claims: 7, grade: "Grade B" },
  { name: "Pricing viability", rating: "Mixed", claims: 5, grade: "Grade B" },
  { name: "Customer demand signals", rating: "Favourable", claims: 9, grade: "Grade C" },
  { name: "Differentiation opportunity", rating: "Favourable", claims: 6, grade: "Grade B" },
  { name: "Market access", rating: "Insufficient evidence", claims: 0, grade: "Data gap" },
  { name: "Evidence confidence", rating: "Favourable", claims: 35, grade: "83% verified" },
];

const audiences = [
  {
    segment: "Founders",
    title: "Early-stage founders",
    text: "Check whether real demand and pricing evidence exist before building or committing capital.",
    bullets: ["Spot unsupported market claims early", "Compare published competitor pricing"],
  },
  {
    segment: "Academia",
    title: "Student and research teams",
    text: "Back capstone theses and venture proposals with source-linked market data instead of uncited summaries.",
    bullets: ["Auditable primary-source citations", "Exportable PDF report artifacts"],
  },
  {
    segment: "Product",
    title: "Product managers",
    text: "Evaluate adjacent categories and feature bets with repeatable inputs and inspectable evidence.",
    bullets: ["Explicit market-boundary confirmation", "Side-by-side feature positioning"],
  },
];

const faqs = [
  {
    question: "Does it guarantee success?",
    answer: "No. It evaluates market conditions and public evidence. Execution, product quality and timing remain up to you.",
  },
  {
    question: "Where does the data come from?",
    answer: "Public market data, government statistics, company pages and permitted public sources. Every claim points back to its origin.",
  },
  {
    question: "Does it judge whether I can build it?",
    answer: "No. This product covers market feasibility only, not technical or financial feasibility.",
  },
];

function ratingTone(rating: SampleRating): string {
  if (rating === "Favourable") return "tone-favourable";
  if (rating === "Mixed") return "tone-mixed";
  return "tone-insufficient";
}

export function LandingPage({ onOpenApp }: LandingPageProps) {
  const [excerptOpen, setExcerptOpen] = useState(true);

  return (
    <div className="landing-page">
      <header className="landing-nav">
        <div className="landing-container landing-nav-inner">
          <a className="landing-brand" href="#top" aria-label="Tracer home">
            <span className="landing-brand-mark" aria-hidden="true">TR</span>
            <span className="landing-brand-name">Tracer</span>
          </a>
          <nav className="landing-nav-links" aria-label="Primary navigation">
            <a className="landing-nav-link" href="#how-it-works">How it works</a>
            <a className="landing-nav-link" href="#sample-dossier">Sample report</a>
            <a className="landing-nav-link" href="#faq">FAQ</a>
            <button className="landing-button landing-button-nav" type="button" onClick={onOpenApp}>
              Open workspace
              <ArrowUpRightIcon />
            </button>
          </nav>
        </div>
      </header>

      <main id="top">
        <section className="landing-hero">
          <div className="landing-container">
            <div className="landing-hero-grid">
              <div className="landing-hero-copy">
                <p className="landing-eyebrow">Evidence-first market feasibility research</p>
                <h1>Find out if your product idea has a market, with proof</h1>
                <p className="landing-hero-lead">
                  Describe your product and confirm the market boundary. Three research agents gather public sources,
                  verify every claim against stored text, and score seven feasibility dimensions.
                </p>
                <div className="landing-hero-actions">
                  <button className="landing-button landing-button-primary" type="button" onClick={onOpenApp}>
                    Start a research run
                    <ArrowUpRightIcon />
                  </button>
                  <a className="landing-button landing-button-secondary" href="#sample-dossier">
                    Inspect sample report
                  </a>
                </div>
                <dl className="landing-principles">
                  <div>
                    <dt>Verbatim check</dt>
                    <dd>Claims match stored source text</dd>
                  </div>
                  <div>
                    <dt>Source tiers</dt>
                    <dd>Graded A to C by origin domain</dd>
                  </div>
                  <div>
                    <dt>Honest gaps</dt>
                    <dd>Missing evidence stays unrated</dd>
                  </div>
                </dl>
              </div>
              <AssessmentPreview />
            </div>
          </div>
        </section>

        <LandingSection
          id="how-it-works"
          number="01"
          label="Process"
          title="How it works"
          description="A deterministic pipeline controls every stage, while language models assist with bounded search planning and extraction."
        >
          <div className="landing-process-grid">
            <ProcessCard
              number="01"
              stage="Intake & confirmation"
              title="Describe your product"
              text="Enter your product idea, target customer, region, and price range, then confirm or edit the proposed market definition before search begins."
              details={[
                ["Product", "Sustainable packaging subscription"],
                ["Region", "India"],
                ["Gate", "User confirms boundary"],
              ]}
            />
            <ProcessCard
              number="02"
              stage="Parallel collection"
              title="Agents do the research"
              text="Market statistics, competitor research, and customer voice agents run concurrently under strict query, time, and model-call budgets."
              details={[
                ["Agents", "Market · Competitor · Voice"],
                ["Verification", "Exact excerpt match"],
                ["Grading", "Domain tiers A–C"],
              ]}
            />
            <ProcessCard
              number="03"
              stage="Assessment & export"
              title="Get a report you can inspect"
              text="Verified claims roll up into seven feasibility dimensions, with source excerpts, unsupported-claim flags, data gaps, and PDF export."
              details={[
                ["Dimensions", "7 deterministic ratings"],
                ["Citations", "Source URL + date + excerpt"],
                ["Output", "Interactive view + PDF"],
              ]}
            />
          </div>
        </LandingSection>

        <section className="landing-section landing-section-tinted">
          <div className="landing-container">
            <LandingSectionHeader
              number="02"
              label="Deliverables"
              title="What you get"
              description="Decision-support artifacts built for checking evidence, not hiding uncertainty."
            />
            <div className="landing-deliverables-top">
              {deliverables.slice(0, 2).map((item) => (
                <DeliverableCard key={item.title} item={item} />
              ))}
            </div>
            <div className="landing-deliverables-bottom">
              {deliverables.slice(2).map((item) => (
                <DeliverableCard key={item.title} item={item} />
              ))}
            </div>
          </div>
        </section>

        <LandingSection
          number="03"
          label="Integrity"
          title="Why it’s different"
          description="Built to separate retrieved evidence from synthesis so reviewers can verify every figure themselves."
        >
          <div className="landing-pillar-grid">
            {pillars.map((pillar) => (
              <article className="landing-pillar" key={pillar.title}>
                <span className="landing-pillar-index">{pillar.index}</span>
                <h3>{pillar.title}</h3>
                <p>{pillar.text}</p>
              </article>
            ))}
          </div>
        </LandingSection>

        <section className="landing-section landing-section-tinted" id="sample-dossier">
          <div className="landing-container">
            <LandingSectionHeader
              number="04"
              label="Report view"
              title="Sample report preview"
              description="An illustrative preview showing the seven feasibility dimensions, verified claim counts, and an inspectable source excerpt."
            />

            <div className="landing-dossier">
              <div className="dossier-header">
                <div>
                  <span className="dossier-kicker">Illustrative report · Run #001</span>
                  <h3>Sustainable packaging subscription</h3>
                  <p className="dossier-sub">B2B recurring packaging for small food businesses · India</p>
                </div>
                <div className="dossier-summary-badge">
                  <span>Overall rating</span>
                  <strong className="rating-pill tone-favourable">Favourable</strong>
                </div>
              </div>

              <div className="dossier-table-wrap">
                <table className="dossier-table">
                  <thead>
                    <tr>
                      <th>Feasibility dimension</th>
                      <th>Rating</th>
                      <th className="num">Verified claims</th>
                      <th>Source tier</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sampleDimensions.map((dim) => (
                      <tr key={dim.name}>
                        <td>{dim.name}</td>
                        <td>
                          <span className={`rating-pill ${ratingTone(dim.rating)}`}>{dim.rating}</span>
                        </td>
                        <td className="num">{dim.claims}</td>
                        <td className="tier-cell">{dim.grade}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="dossier-claim" id="sample-evidence">
                <div className="dossier-claim-bar">
                  <div className="dossier-claim-title">
                    <span className="citation-badge">Grade A · Verified excerpt</span>
                    <span className="claim-meta">Published 2025 · Retrieved 2026-10-15 · Exact substring match</span>
                  </div>
                  <button
                    className="dossier-toggle"
                    type="button"
                    aria-expanded={excerptOpen}
                    onClick={() => setExcerptOpen((open) => !open)}
                  >
                    {excerptOpen ? "Hide source excerpt" : "Inspect source excerpt"}
                  </button>
                </div>
                {excerptOpen && (
                  <div className="dossier-claim-body">
                    <blockquote>
                      “Single-use plastic packaging restrictions in municipal food-service zones have shifted SMB procurement toward certified compostable mailers and containers.”
                    </blockquote>
                    <p className="dossier-source-line">
                      Source: Central Pollution Control Board compliance circular (gov.in) · Mapped to Market size and growth
                    </p>
                  </div>
                )}
              </div>

              <div className="dossier-footer">
                <span>Scope notice: Covers market-feasibility analysis, not technical or financial viability</span>
                <span>6 of 7 dimensions scored · 1 data gap flagged</span>
              </div>
            </div>
          </div>
        </section>

        <LandingSection
          number="05"
          label="Audience"
          title="Who it’s for"
          description="Designed for people who need defensible market evidence before committing engineering or capital."
        >
          <div className="landing-audience-grid">
            {audiences.map((audience) => (
              <article className="landing-audience-card" key={audience.title}>
                <span className="landing-card-tag">{audience.segment}</span>
                <h3>{audience.title}</h3>
                <p>{audience.text}</p>
                <ul>
                  {audience.bullets.map((bullet) => (
                    <li key={bullet}>
                      <CheckIcon />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </LandingSection>

        <section className="landing-section landing-section-tinted" id="faq">
          <div className="landing-container">
            <LandingSectionHeader
              number="06"
              label="Scope & limits"
              title="Frequently asked questions"
              description="Clear boundaries on what the platform checks and where its scope stops."
            />
            <div className="landing-faq">
              {faqs.map((item, index) => (
                <details key={item.question} open={index === 0}>
                  <summary>
                    <span>{item.question}</span>
                    <ChevronIcon />
                  </summary>
                  <p>{item.answer}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-cta" id="early-access">
          <div className="landing-container">
            <div className="landing-cta-card">
              <h2>Test your product idea against real public evidence</h2>
              <p>Create an account or sign in to submit a product intake, confirm its market boundary, and inspect the resulting report.</p>
              <div className="landing-cta-actions">
                <button className="landing-button landing-button-primary" type="button" onClick={onOpenApp}>
                  Open the research workspace
                  <ArrowUpRightIcon />
                </button>
              </div>
              <div className="landing-cta-meta">
                <span>Source-linked findings</span>
                <span>Explicit data gaps</span>
                <span>Market-feasibility scope</span>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-container landing-footer-inner">
          <div className="landing-footer-brand">
            <span className="landing-brand-mark landing-brand-mark-sm" aria-hidden="true">TR</span>
            <span>Tracer</span>
          </div>
          <span>Market Feasibility Intelligence · Evidence-first decision support</span>
        </div>
      </footer>
    </div>
  );
}

function LandingSection({
  id,
  number,
  label,
  title,
  description,
  children,
}: {
  id?: string;
  number: string;
  label: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section className="landing-section" id={id}>
      <div className="landing-container">
        <LandingSectionHeader number={number} label={label} title={title} description={description} />
        {children}
      </div>
    </section>
  );
}

function LandingSectionHeader({
  number,
  label,
  title,
  description,
}: {
  number: string;
  label: string;
  title: string;
  description: string;
}) {
  return (
    <div className="landing-section-header">
      <div>
        <span className="landing-section-kicker">{number} · {label}</span>
        <h2>{title}</h2>
      </div>
      <p>{description}</p>
    </div>
  );
}

function ProcessCard({
  number,
  stage,
  title,
  text,
  details,
}: {
  number: string;
  stage: string;
  title: string;
  text: string;
  details: Array<[string, string]>;
}) {
  return (
    <article className="landing-process-card">
      <div className="landing-card-meta">
        <span>Stage {number}</span>
        <span>{stage}</span>
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
      <dl className="process-specs">
        {details.map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

function DeliverableCard({ item }: { item: Deliverable }) {
  return (
    <article className="landing-deliverable">
      <div className="landing-card-meta">
        <span>{item.step}</span>
        <span>{item.tag}</span>
      </div>
      <h3>{item.title}</h3>
      <p>{item.text}</p>
    </article>
  );
}

function AssessmentPreview() {
  return (
    <aside className="assessment-preview" aria-label="Illustrative feasibility preview">
      <div className="preview-header">
        <div>
          <span className="preview-kicker">Run preview · Illustrative</span>
          <strong>Sustainable packaging subscription</strong>
        </div>
        <span className="rating-pill tone-favourable">Completed</span>
      </div>

      <div className="preview-stats">
        <div>
          <span>Sources retained</span>
          <strong>27</strong>
        </div>
        <div>
          <span>Verified claims</span>
          <strong>42 / 50</strong>
        </div>
        <div>
          <span>Scored dimensions</span>
          <strong>6 / 7</strong>
        </div>
      </div>

      <div className="preview-rows">
        <div className="preview-row">
          <div>
            <span className="citation-badge">Grade A · Verified</span>
            <p>India compostable food-packaging demand grew 14.2% YoY in FY25 across tier-1 delivery corridors.</p>
          </div>
          <span className="row-status tone-favourable">Matched</span>
        </div>

        <div className="preview-row">
          <div>
            <span className="citation-badge citation-badge-muted">Flagged · Unsupported</span>
            <p>Projected 40% cost parity with virgin HDPE by Q2 could not be matched verbatim in source text.</p>
          </div>
          <span className="row-status tone-mixed">Excluded</span>
        </div>

        <div className="preview-row">
          <div>
            <span className="citation-badge citation-badge-muted">Market access</span>
            <p>No primary state-level distributor fee records retrieved in this run.</p>
          </div>
          <span className="row-status tone-insufficient">Data gap</span>
        </div>
      </div>

      <div className="preview-footer">
        <span>Verification: exact substring + domain tier</span>
        <span>Decision-support scope</span>
      </div>
    </aside>
  );
}

function ArrowUpRightIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4.5 11.5L11.5 4.5" />
      <path d="M5.5 4.5H11.5V10.5" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3.5 8.5L6.5 11.5L12.5 4.5" />
    </svg>
  );
}

function ChevronIcon() {
  return (
    <svg className="faq-chevron" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 6L8 10L12 6" />
    </svg>
  );
}
