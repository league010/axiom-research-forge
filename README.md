# Axiom Research Forge

Axiom Research Forge is a research and execution workstation for systematic strategy development, data operations, model diagnostics, and controlled market simulation.

## What it includes

- A multi-workspace web console for data, setup, factor research, model diagnostics, idea generation, execution control, and system settings.
- A backend API for datasets, research runs, model runs, paper workflows, approvals, orders, positions, and environment verification.
- Real exchange integration for sandbox-style execution channels, including Binance Spot Test Network and Binance Futures Demo.
- Local and WSL-friendly Docker workflows for development and production-style validation.

## Main workspaces

- Data Center
- Research Setup
- Factor Lab
- Model Lab
- Paper Studio
- Idea Studio
- Loop Monitor
- Analysis Lab
- Execution
- System Settings

## Local startup

```bash
docker compose -f docker-compose.dev.yml up -d postgres redis backend web
```

Frontend default URL:

```text
http://127.0.0.1:5173
```

Backend default URL:

```text
http://127.0.0.1:18081
```

## Verification

```bash
python -m pytest test/crypto -q
cd web && npm run build
cd web && npx playwright test tests/ui/crypto-platform.spec.ts --reporter=line
```

## Execution channels

- Paper execution
- Spot Demo
- Spot Test Network
- Futures Demo
- Gated live approval

## Notes

- Runtime secrets are expected to be provided through `.env`.
- Exchange sandbox credentials should be used for non-live execution flows.
- WSL production validation is supported through `docker-compose.prod.yml` and the scripts under `deploy/ubuntu/`.
