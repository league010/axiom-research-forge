# Axiom Research Forge Frontend Design Handoff

Date: 2026-04-12  
Audience: Product designer / UI designer / design systems designer  
Purpose: Redesign and polish the current crypto quantitative research interface while preserving the existing product structure and real data workflows.

## 1. Product Positioning

Axiom Research Forge is a crypto quantitative research operating system for:

- Quant researchers
- Factor developers
- Strategy developers
- Systematic execution and risk operators
- Research reviewers who need traceable decisions

The interface should not feel like a generic admin dashboard. It should feel like a professional research terminal: dense, mathematical, calm, and operationally precise.

Current visual direction is a clinical research ledger style:

- Light neutral surfaces
- Compact panels
- High information density
- Small uppercase metadata labels
- Monospace values and IDs
- Low ornamentation
- Clear risk and status signaling

The next design pass should improve usability, interaction hierarchy, visual polish, and research readability without turning the product into a marketing page.

## 2. Important Constraints

Please preserve these constraints in design proposals:

- Keep the 10 existing workspaces.
- Do not remove real-data empty, blocked, loading, or error states.
- Do not replace real API-driven panels with decorative mock data.
- Do not expose full secrets, API keys, or credentials in UI.
- Keep the platform as a research tool, not a consumer trading app.
- Mobile does not need full feature parity, but layouts should not break.
- The current visual system can evolve, but it should remain disciplined and high-density.

## 3. Current Screenshots

Use these screenshots as the current-state baseline.

| Workspace | Screenshot |
|---|---|
| Data Center | [01-data-center.png](./screenshots/01-data-center.png) |
| Research Setup | [02-research-setup.png](./screenshots/02-research-setup.png) |
| Factor Lab | [03-factor-lab.png](./screenshots/03-factor-lab.png) |
| Model Lab | [04-model-lab.png](./screenshots/04-model-lab.png) |
| Paper Studio | [05-paper-studio.png](./screenshots/05-paper-studio.png) |
| Idea Studio | [06-idea-studio.png](./screenshots/06-idea-studio.png) |
| Loop Monitor | [07-loop-monitor.png](./screenshots/07-loop-monitor.png) |
| Analysis Lab | [08-analysis-lab.png](./screenshots/08-analysis-lab.png) |
| Execution | [09-execution.png](./screenshots/09-execution.png) |
| System Settings | [10-system-settings.png](./screenshots/10-system-settings.png) |

## 4. Global Design Problems To Improve

Current UI is functional and information-rich, but several issues remain:

- Some panels are too similar visually, so the page hierarchy can flatten.
- Some forms feel mechanically dense instead of intentionally structured.
- The left navigation is useful, but workspace status counts and states could be more meaningful.
- Mathematical panels need stronger differentiation between summary, diagnostics, drilldown, and decision.
- Tables are readable, but row density, column hierarchy, and sticky headers could be improved.
- Empty states are present, but some need more actionable next steps.
- Some bilingual labels are useful, but naming consistency should be improved.
- Button importance is not always clear; primary, secondary, destructive, and diagnostic actions need clearer semantics.
- The right-side decision layer in Analysis Lab is powerful but visually busy.

## 5. Desired Visual Direction

Aim for a professional terminal-like research system with more deliberate visual hierarchy.

Recommended direction:

- Keep a light neutral base, but introduce stronger tonal layering between shell, panel, control, and data regions.
- Use fewer but more meaningful accent colors:
  - Blue/teal for analytical focus
  - Green for verified/pass/ready
  - Amber for caution/mixed evidence
  - Red for risk/reject/blocked
  - Gray for unavailable/no data
- Make metrics feel like instruments, not generic cards.
- Use compact typography with clear hierarchy:
  - Section titles
  - Metadata labels
  - Numeric values
  - Explanatory copy
- Improve chart/table affordances:
  - Hover explanation
  - Selected row state
  - Active drilldown state
  - Clear “why this matters” annotation

Avoid:

- Large soft SaaS cards with too much whitespace
- Marketing gradients
- Purple AI dashboard styling
- Decorative fake charts
- Over-rounded pill-heavy UI

## 6. Workspace-Level Design Notes

### 6.1 Data Center

Goal: Data governance center.

Improve:

- Make readiness, coverage, row count, latency, and quality summary more prominent.
- Separate “selection”, “backfill operation”, and “governance monitoring” more clearly.
- Heatmap and dataset registry should feel like monitoring instruments.
- Artifacts list should show lineage and data maturity more clearly.

Designer focus:

- Better data quality dashboard hierarchy
- More legible market table
- Stronger right-side governance rail

### 6.2 Research Setup

Goal: Experiment design bench.

Improve:

- Make train/valid/test split visually obvious.
- Make embargo and leakage protection more visible.
- Template library should feel like reusable experiment recipes.
- Runtime and budget estimation should be more compact and actionable.

Designer focus:

- Timeline/split planner clarity
- Experiment template cards
- Dependency preview visualization

### 6.3 Factor Lab

Goal: Factor construction and review lab.

Improve:

- Symbolic editor should feel more like a formula/code workspace.
- Proposal board should better communicate review, shortlist, and quality state.
- Orthogonalization matrix should become visually stronger.
- Explain why IC, RankIC, turnover, and stability matter.

Designer focus:

- Formula editor UX
- Candidate review board
- Matrix + scree + summary layout

### 6.4 Model Lab

Goal: Statistical diagnostic bench for models.

Improve:

- Model diagnostic bench needs stronger center-stage treatment.
- Calibration, residual, feature stability, and peer comparison should be clearer.
- Surface missing artifact states more explicitly when sample-level diagnostics are unavailable.
- Make model run selection and comparison easier.

Designer focus:

- Diagnostic bench hierarchy
- Residual/calibration panels
- Peer model comparison layout

### 6.5 Paper Studio

Goal: Paper-to-research extraction pipeline.

Improve:

- Source intake should feel like the first step in a structured pipeline.
- Provenance viewer should be more visually prominent.
- Extraction status and generated outputs need clearer progression.
- The page should feel less like a static form.

Designer focus:

- Pipeline stages
- Source/provenance layout
- Output artifact cards

### 6.6 Idea Studio

Goal: Natural-language hypothesis generation and convergence.

Improve:

- Candidate generation, linked runs, and promotion actions need stronger flow.
- Distinguish offline candidates from real linked research runs more clearly.
- Candidate cards should better show hypothesis, metrics, status, and next action.

Designer focus:

- Idea-to-candidate-to-run journey
- Candidate ranking cards
- Linked run detail drawer/side panel

### 6.7 Loop Monitor

Goal: Research orchestration and worker control room.

Improve:

- Timeline and queue status should feel more operational.
- Worker heartbeat, retry, resume, and task state need clearer visual contrast.
- Distinguish failed, blocked, queued, running, and completed tasks more strongly.

Designer focus:

- Task timeline
- Worker heartbeat strip
- Recovery controls

### 6.8 Analysis Lab

Goal: Core research decision cockpit.

This is the most important workspace.

Current strengths:

- Real context selection exists.
- Factor, model, strategy, execution, and statistical tabs exist.
- Drilldown table exists.
- Decision notebook, comparison studio, report builder, and assistant exist.

Needs improvement:

- The interaction should feel more guided.
- Current context, active tab, and selected table should be visually connected.
- Comparison Studio should feel like a research workflow, not just a form.
- Analysis Assistant should read more like a concise research conclusion.
- Drilldown tables need better visual affordance and sticky/scroll behavior.
- Model and factor diagnostics need stronger mathematical visualization.

Designer focus:

- Analysis context selector
- Math panel tabs
- Drilldown table interactions
- Right-side decision layer
- Assistant confidence and recommendation UI

### 6.9 Execution

Goal: Controlled execution and risk console.

Improve:

- More clearly separate paper, spot demo, spot testnet, futures demo/testnet, and live.
- Live gate and kill switch should be unmistakable.
- Approval and reject flows need stronger warning states.
- Orders timeline should visually show lifecycle state.

Designer focus:

- Risk/control hierarchy
- Execution mode separation
- Approval affordance
- Order lifecycle timeline

### 6.10 System Settings

Goal: Operations, model routing, and external dependency verification.

Improve:

- Model Routing Matrix is useful but could be more readable.
- Config groups need clearer separation.
- Secret fields should remain masked.
- Verification Center should better communicate pass/warn/blocked/skipped.

Designer focus:

- Routing matrix layout
- Config section hierarchy
- Verification step timeline

## 7. Interaction Improvements Requested

Please propose interaction patterns for:

- Selecting analysis context and switching between linked objects
- Comparing baseline vs candidate
- Saving a decision memo from analysis context
- Promoting a factor/model/strategy candidate
- Explaining insufficient data without frustrating the user
- Showing “why this matters” on statistical metrics
- Making tables easier to scan and filter
- Showing execution risk and approval safety clearly

Recommended interaction details:

- Use selected states aggressively but tastefully.
- Add local filter/search where tables are dense.
- Add hover or inline help for statistical tests.
- Make primary actions visibly different from diagnostic actions.
- Prefer side panels or drawers for detail drilldown instead of forcing page jumps.

## 8. Component-Level Polish Targets

Please focus design polish on these recurring components:

- Workspace shell and navigation state
- Page title/header blocks
- Metric strips and diagnostic cards
- Status badges
- Tables and row states
- Empty / blocked / insufficient-data states
- Timeline rows
- Matrix / heatmap displays
- Form sections
- Right-side decision panels
- Action bars

## 9. Expected Designer Deliverables

Please return:

- A revised visual direction board or style guide
- Updated layouts for all 10 workspaces, with special depth on Analysis Lab
- Component rules for:
  - Metric card
  - Diagnostic panel
  - Table
  - Status badge
  - Empty state
  - Action bar
  - Side rail
- Desktop design at 1440px or wider
- Compact laptop design around 1280px
- Mobile collapse rules, even if mobile is not feature-complete
- Any suggested copy improvements for labels, empty states, and warnings

## 10. Acceptance Criteria For A Redesign

A redesign is successful if:

- It still looks like a professional research operating system.
- It is easier for a quant researcher to find signal quality, model risk, and execution risk.
- It makes Analysis Lab feel like a cockpit, not a report dump.
- It keeps high information density without visual clutter.
- It improves interaction clarity without hiding advanced controls.
- It preserves real-data states and does not rely on fake decorative content.
- It never exposes secrets or complete credentials.

## 11. Notes For Implementation Handoff

Current frontend stack:

- Vue 3
- Vite
- Element Plus
- ECharts / vue-echarts

Design proposals should map to this stack. Avoid assuming a full framework rewrite.

Important implementation principle:

- Existing backend routes and real data bindings should remain intact.
- Visual redesign should work with partial, empty, blocked, and insufficient-data payloads.
- If a chart or panel requires data not currently available, design the empty/insufficient state rather than inventing data.

