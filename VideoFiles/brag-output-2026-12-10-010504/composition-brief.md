# Hyperframes Composition Brief: TRACER — Market Feasibility Intelligence

## Objective
Create a 25-second polished, high-contrast editorial launch film for **TRACER — Market Feasibility Intelligence**, built around Hormozi's Value Equation, Call-Out → Value → CTA, and Radical Verifiability.

## Output
- Composition directory: `brag-output-2026-12-10-010504/composition/`
- Rendered video: `brag-output-2026-12-10-010504/brag.mp4`
- Format: `landscape` — `1920x1080` at `30fps`
- Duration: `25` seconds (`data-duration="25"`)

## Source Material
- Project root: `/Users/shubham/Developement/Projects/Final_year_project`
- Primary files read:
  - `readme.md`
  - `DESIGN.md`
  - `frontend/src/styles/tokens.css`
  - `frontend/src/styles/globals.css`
  - `frontend/src/features/landing/LandingPage.tsx`
  - `frontend/src/features/landing/landing.css`
  - `frontend/src/components/forms/ProductIntakeForm.tsx`
  - `frontend/src/components/forms/MarketDefinitionConfirmation.tsx`
  - `frontend/src/features/runs/newRun.tsx`
  - `frontend/src/features/runs/RunDetail.tsx`
  - `frontend/src/features/runs/models.ts`
- Product name: `TRACER` (`Market Feasibility Intelligence`)
- Tagline / strongest claims (verbatim from project):
  - `"Find out if your product idea has a market, with proof."`
  - `"Every material finding should lead to its source in two clicks or fewer."`
  - `"Make the boundary explicit."`
  - `"No silent guesses. Start a research run."`
- Wedge sentence (from creative direction):
  - `"AI chat guesses your market. Tracer proves it — or labels the gap."`
- Key UI & visual moments to recreate:
  1. `VerificationWidget` (`Claim status: VERIFIED / FLAGGED`, `Unverified data: SHOWN AS A GAP`)
  2. `ProductIntakeForm` → `MarketDefinitionConfirmation` gate (`01 Define product → 02 Confirm market`, cursor clicking `Confirm market definition ↗`)
  3. 3 concurrent bounded agents (`Market statistics`, `Competitor research`, `Customer voice`) + Deterministic Python Verifier (`exact / fuzzy / missing`, `A–D` grades, `<3 sources` or `<2 verified mentions` theme refusal, explicit gap preservation)
  4. `DOSSIER #TR-9042` (`B2B fleet telematics for regional couriers`) with 7 feasibility dimensions (`Demand urgency`, `Willingness to pay`, `Market size`, `Competitor saturation`, `Customer pain`, `Distribution ease`, `Regulatory`), 2-click claim, terracotta `DATA GAP` badge, and `EXPORT: PDF / JSON`

## Creative Direction
- Tone preset: `polished`
- Creative direction: High-contrast editorial product-launch film for founders, product managers, and analysts — built around Hormozi's Value Equation, Call-Out → Value → CTA, and Radical Verifiability.
- LOOK line: Editorial architectural paper (`#fcfcfb`, 32px `#111111` at 4.5% grid lines, 1–2px `#10151b` ink borders, `4px–8px` hard offset shadows) alternating with deep command workspace (`#10151b` solid ground with subtle `#3c93d2` radial focal glow), `Inter` 700/800 tight-tracked display type (`-0.035em`), `JetBrains Mono` telemetry markers, and rationed semantic accents (`#3c93d2` workspace blue, `#318066` verified green, `#ac701b` mixed amber, `#b8554f` data-gap terracotta).
- BANNED: Generic SaaS copy, glowing neon cyberpunk grids, waveform bars, pulsing loops on landed titles, fabricated customer testimonials or live database rows, automated run-comparison/longitudinal-diffing claims, or startup-success prediction claims.

## Visual Identity
- Dark Ground: `#10151b` (`--ink-950`), Panel Dark: `#172027` (`--ink-900`)
- Paper Ground: `#fcfcfb` (`--landing-canvas`), Card Paper: `#fbfcfa` (`--paper-0`), Subtle Paper: `#f2f2f0`
- Text on Paper: `#10151b`, Secondary: `#30404a`, Muted: `#6c7b82`
- Text on Dark: `#f8fbfa`, Muted on Dark: `#a5b0b3`
- Accents:
  - Workspace Blue: `#3c93d2` (tint `#e8f3fa`)
  - Verified / Favourable Green: `#318066` (tint `#e7f3ee`)
  - Mixed Amber: `#ac701b` (tint `#fff4df`)
  - Data Gap Terracotta: `#b8554f` (tint `#fbeceb`)
- Fonts (bundled in Hyperframes): `Inter` (display + body), `JetBrains Mono` (telemetry markers, labels, codes)

## Storyboard Summary
1. `scene-hook` (0.0s–3.5s, 3.5s): Dark `#10151b` interrupt `"Your last AI market report guessed half its numbers."` → hard cut at 1.45s to `#fcfcfb` 32px architectural grid paper with `"Find out if your product idea has a market, with proof."` + `VerificationWidget`.
2. `scene-boundary` (3.5s–8.5s, 5.0s): `01 Define product → 02 Confirm market` gate (`ProductIntakeForm` summary → `MarketDefinitionConfirmation`), simulated cursor checks confirmation box and clicks `Confirm market definition ↗` at ~6.9s.
3. `scene-engine` (8.5s–15.5s, 7.0s): `#10151b` command workspace with wedge headline `"AI chat guesses your market. Tracer proves it — or labels the gap."`, 3 bounded concurrent agent lanes (`Market statistics`, `Competitor research`, `Customer voice`) landing on beat grid, feeding the Deterministic Python Verifier (`exact / fuzzy / missing`, `A–D` grades, `<3 sources / <2 mentions` refusal, explicit partial-run gap preservation) locking at 13.11s.
4. `scene-dossier` (15.5s–21.5s, 6.0s): `DOSSIER #TR-9042 · ILLUSTRATIVE` specimen card showing all 7 feasibility dimensions, 2-click primary-source claim (`"Every material finding should lead to its source in two clicks or fewer."`), terracotta `DATA GAP` badge on `06. Distribution ease`, and `EXPORT: PDF / JSON` bar.
5. `scene-outro` (21.5s–25.0s, 3.5s): Clean `#10151b` lockup: `TRACER // Market Feasibility Intelligence` — `"No silent guesses. Start a research run."` + `v0.9 · EARLY PROJECT · IN DEVELOPMENT · MARKET FEASIBILITY ONLY`.

## Audio
- Audio role: Steady, clean rhythmic bed with low-HF-risk UI & impact accents
- Music: `assets/music/happy-beats-business-moves-vol-12-by-ende-dot-app.mp3` (109.96 BPM)
- Music treatment: `data-start="0" data-duration="25" data-volume="0.32"` with `data-fade-in="0.25" data-fade-out="1.2"`
- Music cue guidance: Bundled preset cues (`happy-beats-business-moves-vol-12-by-ende-dot-app.music-cues.md`):
  - Strong cue locks: `8.74s` (Scene 3 workspace arrival), `13.11s` (Deterministic Python Verifier lock), `18.56s` (Dossier `DATA GAP` & export emphasis), `22.93s` (Outro lockup arrival).
  - Beat grid windows: `9.29, 9.83, 10.37` (3 concurrent agents), `15.84, 16.38, 16.93` (7-dimension bar sweep).
- Audio-reactive treatment: Extract per-frame audio data (`extract-audio-data.py --fps 30 --bands 8`) and apply subtle build-time bass/RMS modulation (3–5% glow/opacity modulation) to the dark command workspace ambient glow and active card border presence — zero waveforms or strobing.
- SFX selection (low/medium HF risk from `sfx-analysis.md`):
  - `assets/sfx/impact/impactSoft_medium_001.ogg` (1.45s hard cut to paper; 8.74s engine ignition)
  - `assets/sfx/interface/click_003.ogg` (5.80s checkbox tick; 6.90s `Confirm market definition` click; 19.66s export highlight)
  - `assets/sfx/impact/impactSoft_medium_004.ogg` (7.05s boundary confirmed; 15.50s dossier cut)
  - `assets/sfx/interface/bong_001.ogg` (13.11s Python verifier lock; 18.56s `DATA GAP` badge lock)
  - `assets/sfx/impact/impactBell_heavy_000.ogg` (22.93s outro lockup)
