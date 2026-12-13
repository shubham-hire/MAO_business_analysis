# Hyperframes Composition Brief: Tracer

## Objective
Create a 20-second polished launch-style brag video for **Tracer (Market Feasibility Intelligence)** that showcases its architectural dossier design and end-to-end evidence-first workflow (`Define & confirm boundary → Verification pipeline → Cited feasibility report & data gaps`).

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080 (30fps)
- Duration: 20s

## Source Material
- Project root: `/Users/shubham/Developement/Projects/Final_year_project`
- Primary files read: `readme.md`, `DESIGN.md`, `frontend/index.html`, `frontend/src/styles/tokens.css`, `frontend/src/styles/globals.css`, `frontend/src/features/landing/LandingPage.tsx`, `frontend/src/features/landing/landing.css`, `frontend/src/features/runs/newRun.tsx`, `frontend/src/components/forms/MarketDefinitionConfirmation.tsx`, `frontend/src/features/runs/RunDetail.tsx`, `frontend/src/features/runs/fixtures.ts`
- Product name: Tracer (Market Feasibility Intelligence)
- Tagline / strongest claim: *"Find out if your product idea has a market, with proof."* / *"Evidence-first market research. No silent guesses."*
- Key UI or visual moment to recreate:
  1. `VerificationWidget` on `#fcfcfb` 32px grid paper with `#111111` ink border & `6px 6px 0 #111111` shadow (`Unverified data → SHOWN AS A GAP`).
  2. `MarketDefinitionConfirmation` scope gate (`01 Define product → 02 Confirm market`) for `Sustainable packaging subscription` (`India · B2B recurring packaging for small food businesses`).
  3. `RunDetail` (`003 / RUN OVERVIEW`) dark `#10151b` pipeline stages (`Market statistics`, `Competitor research`, `Evidence verification`, `Feasibility assessment`) tallying `42` verified records.
  4. `Sample Dossier / ReportView` showing 7-area feasibility ratings (`Favourable`, `Mixed`, `Insufficient`), grounded claim quote, and explicit data gap notice.
- Copy that must appear verbatim:
  - `Find out if your product idea has a market, with proof.`
  - `Unverified data: SHOWN AS A GAP`
  - `Confirmation is required before the pipeline can run.`
  - `Every material finding should lead to its source in two clicks or fewer.`
  - `No silent guesses. Missing data is labelled.`

## Creative Direction
- Tone preset: `polished`
- Creative direction: Architectural evidence-first dossier film — confident, editorial, disciplined restraint.
- Interpretation: Contrast `#fcfcfb` grid paper and hard `#111111` ink borders against `#10151b` command-center dark mode. Let landed titles hold dead still with generous reading time; snap key structural transitions to strong beats.
- Angle: AI research tools usually invent plausible market numbers. Tracer makes provenance and explicit data gaps the product.
- Hook: `VerificationWidget` and hero headline on architectural grid paper: *"Find out if your product idea has a market, with proof."*
- Outro / punchline: `(TR) TRACER — Evidence-first market research. No silent guesses.`
- Avoid:
  - Generic SaaS language
  - Abstract filler visuals
  - Unrelated visual redesign
  - Waveform bars, equalizers, or pulsing title loops

## Visual Identity
- LOOK: Architectural dossier paper `#fcfcfb` (`#f2f2f0` cards, `#111111` 2px ink borders, `6px 6px 0 #111111` offset shadows) alternating with `#10151b` dark mission-control surfaces (`#3c93d2` accent, `#318066` favourable, `#ac701b` mixed, `#c54c2c` gap); `Inter` display/body + `JetBrains Mono` telemetry markers; BANNED: glowing neon gradients, bouncy UI cards, floating loops.
- Background: `#fcfcfb` (landing / report), `#10151b` (workspace pipeline / outro)
- Text: `#111111` (light paper), `#f8fbfa` (dark surface)
- Accent: `#3c93d2` (primary blue), `#318066` (success/favourable), `#ac701b` (warning/mixed), `#c54c2c` (gap/danger)
- Display font: `Inter`
- Body font: `Inter`, monospace accents in `JetBrains Mono`
- Visual references from the project: `landing.css` grid lines & verification widget, `globals.css` topbar brand mark & dark metric strip, `RunDetail.tsx` stage list & report rating badges.

## Storyboard
Use the storyboard in `brag-output/brag-plan.md` as the creative contract.

Scene summary:
1. Hook & Thesis — `4.40s` (`0.00s – 4.40s`) — Grid-paper hero *"Find out if your product idea has a market, with proof."* + `VerificationWidget` resolving `Unverified data → SHOWN AS A GAP`.
2. Define & Confirm Boundary — `4.34s` (`4.40s – 8.74s`) — `01 Define product → 02 Confirm market` gate for `Sustainable packaging subscription`, cursor clicks `Confirm market definition ↗` before the `8.74s` beat.
3. Verification Pipeline — `4.37s` (`8.74s – 13.11s`) — Dark `#10151b` `003 / RUN OVERVIEW` stages ticking to `COMPLETED` on beat grid while verified claims reach `42`.
4. Cited Feasibility Report — `4.36s` (`13.11s – 17.47s`) — Dossier ratings (`Demand urgency: Favourable`, `Willingness to pay: Mixed`, `Market size: Favourable`, `Distribution ease: Insufficient`), citation quote, and `DATA GAP` banner.
5. Outro & Brand Lockup — `2.53s` (`17.47s – 20.00s`) — `(TR) TRACER` mark and tagline *"Evidence-first market research. No silent guesses."* held dead-still for 2s+ while music fades out.

## Audio
- Audio role: Warm, steady editorial bed with sparse, low-HF-risk UI accents.
- Audio arc: Steady `0.30` bed enters over `0.4s`, supports cursor click (`~8.19s`) and two major beat-locked transitions (`8.74s`, `13.11s`), peaks with one clean chime on the `17.47s` brand lockup, and fades out over `1.2s`.
- Music: `happy-beats-business-moves-vol-12-by-ende-dot-app.mp3`
- Music treatment: `data-start="0"`, `data-duration="20"`, `data-volume="0.30"`, `data-fade-in="0.4"`, `data-fade-out="1.2"`.
- Music cue guidance: `/Users/shubham/.gemini/config/skills/brag/assets/music/cues/happy-beats-business-moves-vol-12-by-ende-dot-app.music-cues.json` (109.96 BPM). Lock Scene 3 entry at `8.74s`, Scene 4 entry at `13.11s`, and Scene 5 outro at `17.47s`. Align Scene 3 stage completions to `9.29s`, `10.37s`, `11.46s`, `12.55s` and Scene 4 rating bars to `13.64s`, `14.73s`, `15.84s`.
- Audio-reactive treatment: Subtle; pre-extract 30fps RMS/band energy via `media-use/audio/scripts/extract-audio-data.py` and modulate verification card shadow/accent highlight and outro `(TR)` ring border luminosity (no bars, no text scaling).
- SFX posture: Minimal (`polished`), low HF risk (`sfx-analysis.md` safe picks).
- Audio-coupled moments:
  - Scene 1 (`1.80s`) — soft settle drop (`interface/drop_001.ogg` or `impact/impactSoft_medium_001.ogg`)
  - Scene 2 (`8.19s`) — simulated cursor click (`interface/click_003.ogg`)
  - Scene 3 (`8.74s`) — beat-locked transition (`impact/impactSoft_medium_001.ogg`)
  - Scene 4 (`13.11s`) — report reveal (`impact/impactSoft_medium_004.ogg`)
  - Scene 5 (`17.47s`) — final brand chime (`interface/bong_001.ogg`)
- SFX selection guidance: Keep all SFX on a single non-overlapping track (`data-track-index="11"`), volume `0.50–0.65`, aligned to motion transients.
- SFX analysis guidance: `/Users/shubham/.gemini/config/skills/brag/assets/sfx/sfx-analysis.md`
- Audio files: Copy selected music & SFX into `brag-output/composition/assets/`.

## Hyperframes Instructions
Follow `hyperframes`, `hyperframes-registry`, `media-use`, and `hyperframes-cli`.
Requirements:
- Keep all text ≥ 28px if held ≥ 0.5s (`text_below_floor`), or use clean architectural sizing (28px+ for readable labels, 48–88px for headlines) with WCAG AA contrast (`#111111` on `#fcfcfb` / `#ffffff`, `#f8fbfa` on `#10151b`, `#525860` or `#30404a` for secondary labels so contrast ≥ 4.5:1!).
- Ensure frame 0 is fully populated (`first_frame_empty` check) — Scene 1 headline and verification frame visible at `t = 0` or opening smoothly without blank canvas!
- Use sub-compositions in `compositions/` (`scene-1-hook.html` through `scene-5-outro.html`), root `index.html` declares `data-composition-variables` for re-brandability, registers `window.__timelines["main"]`, and mounts each scene cleanly on `data-track-index="1"`.
- Run `hyperframes check --json --snapshots` and fix every error before rendering to `brag-output/brag.mp4`.
