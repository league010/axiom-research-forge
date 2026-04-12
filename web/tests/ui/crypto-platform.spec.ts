import { expect, test } from '@playwright/test';

test('crypto platform key workspaces render with mocked backend', async ({ page }) => {
  const navClick = async (label: string) => {
    await page.locator('button.shell-nav-item').filter({ hasText: label }).first().click();
  };

  const dataset = {
    dataset_id: 'ds-1',
    name: 'Mock Dataset',
    market_types: ['usdt_m_perp'],
    symbols: ['BTCUSDT', 'ETHUSDT'],
    data_types: ['bars', 'funding'],
    actual_range: { start: '2025-01-01', end: '2025-03-31' },
  };
  const researchRuns = [{ research_run_id: 'rr-1', dataset_id: 'ds-1', status: 'completed', current_step: 'completed', metadata: { result_summary: 'factor run completed' } }];
  const modelRuns = [{ model_run_id: 'mr-1', dataset_id: 'ds-1', name: 'Mock Model', status: 'completed', current_step: 'completed', metadata: { family: 'factor_forecast', result_summary: 'model run completed' } }];
  const paperJobs = [{ paper_job_id: 'pj-1', dataset_id: 'ds-1', title: 'Mock Paper', status: 'completed' }];
  const backtests = [{ backtest_id: 'bt-1', strategy_id: 'st-1', dataset_id: 'ds-1', metrics: { sharpe: 1.23, rank_ic: 0.08, turnover: 0.22, annualized_return_net: 0.31 } }];
  const strategies = [{ strategy_id: 'st-1', name: 'Mock Strategy', version: 'v1', signal_spec: { family: 'cross_sectional', portfolio_mode: 'market_neutral' } }];
  const approvals = [{ approval_id: 'ap-1', strategy_id: 'st-1', mode: 'spot_demo', status: 'pending' }];
  const ideaJobs = [{ idea_job_id: 'ij-1', idea_text: 'Funding carry with momentum confirmation', target_type: 'factor', objective: 'rank_ic', status: 'completed', best_candidate_id: 'cand-1' }];
  const candidatesByJob: Record<string, any[]> = {
    'ij-1': [{ candidate_id: 'cand-1', idea_job_id: 'ij-1', name: 'carry_momentum_1', hypothesis: 'factor hypothesis', score: 0.08, linked_object_type: 'research_run', linked_object_id: 'rr-1', metrics: { linked_task_status: 'completed', rank_ic: 0.08 }, status: 'completed' }],
  };
  const linkedRunsByJob: Record<string, any[]> = {
    'ij-1': [{ candidate_id: 'cand-1', candidate_name: 'carry_momentum_1', linked_object_type: 'research_run', linked_object_id: 'rr-1', status: 'completed', summary: 'factor run completed', metrics: { linked_task_status: 'completed', rank_ic: 0.08 }, artifacts: [{ artifact_id: 'a-1' }], reports: [{ report_id: 'r-1' }], target_workspace: 'factor', analysis_owner_type: 'research_run', analysis_owner_id: 'rr-1' }],
  };
  const experimentTemplates = [{ template_id: 'tpl-1', title: 'Carry Template', template_type: 'research', payload: { loop_n: 6, budget_mode: 'balanced', max_llm_calls: 24 } }];
  const factorProposals = [{ proposal_id: 'fp-1', title: 'carry_momentum_v1', idea_text: 'carry plus momentum', symbolic_text: 'zscore(funding_rate) * rank(ret_4 / vol_16)', source: 'manual', review_state: 'review', shortlist_state: 'candidate', quality_score: 0.72, expression_tree: { tokens: ['zscore', 'funding_rate', 'rank', 'ret_4', 'vol_16'] } }];

  await page.route('**/api/crypto/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    const json = (body: unknown) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });

    if (path === '/api/crypto/markets') {
      return json([{ instrument_id: 'm-1', symbol: 'BTCUSDT', market_type: 'usdt_m_perp', quote_asset: 'USDT', status: 'TRADING', data_capabilities: ['bars', 'funding'] }]);
    }
    if (path === '/api/crypto/datasets') {
      return json([dataset]);
    }
    if (path === '/api/crypto/data/quality') {
      return json([{ quality_id: 'q-1', data_type: 'bars', maturity_tier: 3, raw_rows: 1200, cleaned_rows: 1180, missing_segment_count: 2, invalid_row_count: 4 }]);
    }
    if (path === '/api/crypto/data/artifacts') {
      return json([{ artifact_id: 'da-1', artifact_type: 'cleaned_parquet', uri: 'file://mock/cleaned.parquet' }]);
    }
    if (path === '/api/crypto/research-runs') {
      return json(researchRuns);
    }
    if (path === '/api/crypto/model-runs') {
      return json(modelRuns);
    }
    if (path === '/api/crypto/paper-jobs') {
      return json(paperJobs);
    }
    if (path === '/api/crypto/idea-jobs' && method === 'GET') {
      return json(ideaJobs);
    }
    if (path === '/api/crypto/idea-jobs' && method === 'POST') {
      const payload = request.postDataJSON() as Record<string, unknown>;
      const ideaJob = {
        idea_job_id: `ij-${ideaJobs.length + 1}`,
        idea_text: payload.idea_text || 'new idea',
        target_type: payload.target_type || 'factor',
        objective: payload.objective || 'rank_ic',
        status: 'draft',
      };
      ideaJobs.unshift(ideaJob as any);
      candidatesByJob[ideaJob.idea_job_id] = [];
      linkedRunsByJob[ideaJob.idea_job_id] = [];
      return json(ideaJob);
    }
    if (path.endsWith('/run')) {
      const jobId = path.split('/')[4];
      candidatesByJob[jobId] = candidatesByJob[jobId] || [{ candidate_id: `cand-${jobId}`, idea_job_id: jobId, name: 'generated_candidate', hypothesis: 'generated hypothesis', score: 0.11, linked_object_type: 'research_run', linked_object_id: 'rr-1', metrics: { linked_task_status: 'completed', rank_ic: 0.11 }, status: 'completed' }];
      linkedRunsByJob[jobId] = linkedRunsByJob[jobId] || [{ candidate_id: `cand-${jobId}`, candidate_name: 'generated_candidate', linked_object_type: 'research_run', linked_object_id: 'rr-1', status: 'completed', summary: 'factor run completed', metrics: { linked_task_status: 'completed', rank_ic: 0.11 }, artifacts: [{ artifact_id: 'a-1' }], reports: [{ report_id: 'r-1' }], target_workspace: 'factor', analysis_owner_type: 'research_run', analysis_owner_id: 'rr-1' }];
      return json({ job: ideaJobs.find((item) => item.idea_job_id === jobId), candidates: candidatesByJob[jobId], best_candidate: candidatesByJob[jobId][0] });
    }
    if (path.match(/^\/api\/crypto\/idea-jobs\/[^/]+\/candidates$/)) {
      const jobId = path.split('/')[4];
      return json(candidatesByJob[jobId] || []);
    }
    if (path.match(/^\/api\/crypto\/idea-jobs\/[^/]+\/linked-runs$/)) {
      const jobId = path.split('/')[4];
      return json(linkedRunsByJob[jobId] || []);
    }
    if (path.match(/^\/api\/crypto\/idea-jobs\/[^/]+\/refresh$/)) {
      const jobId = path.split('/')[4];
      return json({ job: ideaJobs.find((item) => item.idea_job_id === jobId), candidates: candidatesByJob[jobId] || [], linked_runs: linkedRunsByJob[jobId] || [] });
    }
    if (path.includes('/promote')) {
      return json({ status: 'promoted' });
    }
    if (path === '/api/crypto/strategies') {
      return json(strategies);
    }
    if (path === '/api/crypto/backtests') {
      return json(backtests);
    }
    if (path === '/api/crypto/execution-plans') {
      return json([{ plan_id: 'pl-1', strategy_id: 'st-1', mode: 'spot_demo', orders: [{ order_id: 'o-1' }], approved: false }]);
    }
    if (path === '/api/crypto/approvals') {
      return json(approvals);
    }
    if (path === '/api/crypto/orders') {
      return json([{ order_id: 'o-1', strategy_id: 'st-1', status: 'submitted', symbol: 'BTCUSDT', side: 'BUY', quantity: 0.001, price: 60000 }]);
    }
    if (path === '/api/crypto/positions') {
      return json([{ snapshot_id: 'pos-1', strategy_id: 'st-1', positions: [{ symbol: 'BTCUSDT', quantity: 0.001 }] }]);
    }
    if (path === '/api/crypto/tasks') {
      return json([{ task_id: 'task-1', task_type: 'research_run', status: 'completed' }]);
    }
    if (path === '/api/crypto/workers') {
      return json([{ worker_id: 'worker-1', status: 'idle' }]);
    }
    if (path === '/api/crypto/risk/events') {
      return json([{ risk_event_id: 'risk-1', event_type: 'kill_switch', payload: { status: 'inactive' } }]);
    }
    if (path === '/api/crypto/memos') {
      return json([{ memo_id: 'memo-1', title: 'Decision memo', summary: 'keep candidate', owner_type: 'comparison', owner_id: 'cmp-1' }]);
    }
    if (path === '/api/crypto/health') {
      return json({ status: 'ok', env: { status: 'ok', mode: 'offline-safe' }, quota_safe: true });
    }
    if (path === '/api/crypto/data/snapshot-lineage/ds-1') {
      return json({ dataset_id: 'ds-1', nodes: [{ id: 'ds-1', label: 'Mock Dataset', status: 'frozen' }], edges: [] });
    }
    if (path.startsWith('/api/crypto/analysis/statistical/')) {
      return json({
        status: 'ok',
        summary_cards: [
          { key: 'sample_count', label: 'Sample Count', value: 32, why: 'Number of usable observations.' },
          { key: 'mean', label: 'Mean', value: 0.01, why: 'Average value of the selected sample.' },
        ],
        diagnostic_cards: [
          { key: 'ljung_box', label: 'Ljung-Box', statistic: 4.1, p_value: 0.12, status: 'no strong autocorrelation' },
          { key: 'jarque_bera', label: 'Jarque-Bera', statistic: 2.4, p_value: 0.08, status: 'tail looks acceptable' },
        ],
        qq_plot: { points: [{ theoretical: -1, sample: -0.8 }, { theoretical: 0, sample: 0.02 }, { theoretical: 1, sample: 0.9 }] },
        acf: { lags: [0, 1, 2], values: [1, 0.2, -0.1] },
        pacf: { lags: [0, 1, 2], values: [1, 0.15, -0.05] },
        confidence_interval: { mean: 0.01, lower: -0.02, upper: 0.04 },
        ttest: { t_stat: 2.1, p_value: 0.03, significant: true },
        ljung_box: { statistic: 4.1, p_value: 0.12, significant: false },
        adf: { statistic: -3.2, p_value: 0.02, stationary: true },
        kpss: { statistic: 0.21, p_value: 0.09, stationary: true },
        arch_effect: { statistic: 1.8, p_value: 0.24, effect_detected: false },
        tables: {
          diagnostics: {
            title: 'Diagnostic Summary',
            columns: ['label', 'statistic', 'p_value', 'status'],
            rows: [{ label: 'Ljung-Box', statistic: 4.1, p_value: 0.12, status: 'no strong autocorrelation' }],
            why: 'Dependence and tail tests should be read together.',
          },
        },
        assistant_summary: {
          conclusion: 'Distribution diagnostics are usable.',
          conclusion_detail: 'The sample is large enough for a first-pass view.',
          risk: 'Tail shape should still be monitored.',
          risk_detail: 'Do not trust average performance without dependence checks.',
          suspicion: 'No dominant suspicious pattern is visible.',
          suspicion_detail: 'Current diagnostics do not show a single fatal flaw.',
          next_step: 'Review diagnostics together before promotion.',
          next_step_detail: 'Use significance and dependence tests jointly.',
          confidence: 'mixed',
        },
        default_table_key: 'diagnostics',
      });
    }
    if (path === '/api/crypto/analysis/model/mr-1') {
      return json({
        status: 'ok',
        summary_cards: [
          { key: 'validation_metric', label: 'Validation', value: 0.42, why: 'Validation quality is the first screen.' },
          { key: 'test_metric', label: 'Test', value: 0.33, why: 'Out-of-sample quality matters more than leaderboard rank.' },
          { key: 'validation_gap', label: 'Val/Test Gap', value: 0.09, why: 'A wide gap often signals fragility.' },
          { key: 'calibration_error', label: 'Calibration Error', value: 0.07, why: 'Calibration matters when forecasts drive sizing.' },
        ],
        charts: [
          { key: 'prediction_scatter', title: 'Prediction vs Realized', why: 'Check whether ranking survives out of sample.', rows: [{ label: 'Mock Model', prediction: 0.42, realized: 0.33 }] },
        ],
        tables: {
          model_peer_table: {
            title: 'Peer Model Table',
            columns: ['model_run_id', 'name', 'status', 'validation_metric', 'test_metric', 'calibration_error', 'top_feature'],
            rows: [{ model_run_id: 'mr-1', name: 'Mock Model', status: 'completed', validation_metric: 0.42, test_metric: 0.33, calibration_error: 0.07, top_feature: 'mom' }],
            why: 'Peer runs provide the simplest guardrail against overfitting to one run.',
          },
          calibration_proxy: {
            title: 'Calibration / Decile Table',
            columns: ['bucket', 'prediction_mean', 'target_mean', 'mae'],
            rows: [{ bucket: 'peer_1', prediction_mean: 0.42, target_mean: 0.33, mae: 0.09 }],
            why: 'Calibration should be monotone if scores carry information.',
          },
          feature_importance: {
            title: 'Feature Importance',
            columns: ['feature', 'importance'],
            rows: [{ feature: 'mom', importance: 0.7 }],
            why: 'Feature concentration can indicate fragility.',
          },
        },
        assistant_summary: {
          conclusion: 'Model quality is directionally promising.',
          conclusion_detail: 'Validation remains above test quality with manageable calibration error.',
          risk: 'Generalization gap is present.',
          risk_detail: 'Validation still exceeds test and should be watched closely.',
          suspicion: 'Feature concentration may create fragility.',
          suspicion_detail: 'Momentum dominates the current feature stack.',
          next_step: 'Review peer ranking and calibration together.',
          next_step_detail: 'Do not promote on validation alone.',
          confidence: 'mixed',
        },
        default_table_key: 'calibration_proxy',
      });
    }
    if (path === '/api/crypto/analysis/execution/pl-1') {
      return json({
        status: 'ok',
        summary_cards: [
          { key: 'orders', label: 'Orders', value: 3, why: 'Total lifecycle observations.' },
          { key: 'fill_ratio', label: 'Fill Ratio', value: 1, why: 'Fully filled orders are preferable.' },
          { key: 'cancel_ratio', label: 'Cancel Ratio', value: 0, why: 'High cancel ratios indicate poor placement quality.' },
          { key: 'delay_p95', label: 'P95 Delay', value: 1.2, why: 'Tail latency often hurts more than mean latency.' },
        ],
        tables: {
          timeline: {
            title: 'Order Timeline',
            columns: ['event_time', 'event_type', 'order_id', 'symbol', 'status', 'quantity'],
            rows: [{ event_time: '2026-01-01T00:00:00Z', event_type: 'order_created', order_id: 'o-1', symbol: 'BTCUSDT', status: 'FILLED', quantity: 0.001 }],
            why: 'Inspect the exact lifecycle sequence when fills, cancels, and delays diverge.',
          },
          lifecycle_buckets: {
            title: 'Lifecycle Buckets',
            columns: ['status', 'count', 'quantity'],
            rows: [{ status: 'FILLED', count: 1, quantity: 0.001 }],
            why: 'Status buckets show whether the strategy mainly fills, cancels, or stalls.',
          },
        },
        assistant_summary: {
          conclusion: 'Execution quality is stable.',
          conclusion_detail: 'Fill ratio is strong and no cancellations are visible.',
          risk: 'Cancellation pressure is not the dominant risk.',
          risk_detail: 'Tail latency should still be monitored.',
          suspicion: 'Lifecycle outliers should still be reviewed.',
          suspicion_detail: 'Even good fills can hide venue-specific friction.',
          next_step: 'Review timeline and lifecycle buckets together.',
          next_step_detail: 'Use slippage and delay as secondary checks.',
          confidence: 'strong',
        },
        default_table_key: 'timeline',
      });
    }
    if (path === '/api/crypto/comparisons') {
      return json([{
        comparison_id: 'cmp-1',
        comparison_type: 'backtest',
        members: [{ id: 'bt-1', type: 'backtest' }, { id: 'bt-2', type: 'backtest' }],
        metrics: { aligned_metric_count: 2, member_count: 2 },
        aligned_metrics: ['rank_ic', 'sharpe'],
        differences: [{ metric: 'rank_ic', spread: 0.04 }],
        winner_by_metric: { rank_ic: { member_id: 'bt-1', value: 0.08 } },
      }]);
    }
    if (path.match(/^\/api\/crypto\/(research-runs|model-runs|paper-jobs)\/[^/]+\/events$/)) {
      return json([{ event_id: 'ev-1', event_type: 'run.completed' }]);
    }
    if (path.match(/^\/api\/crypto\/artifacts\//)) {
      return json([{ artifact_id: 'art-1', artifact_type: 'report', owner_id: 'rr-1', uri: 'metadata://artifact' }]);
    }
    if (path.match(/^\/api\/crypto\/reports\//)) {
      return json([{ report_id: 'rep-1', owner_id: 'rr-1', title: 'Mock report', summary: 'ok' }]);
    }
    if (path === '/api/crypto/experiment-templates' && method === 'GET') {
      return json(experimentTemplates);
    }
    if (path === '/api/crypto/experiment-templates' && method === 'POST') {
      const payload = request.postDataJSON() as Record<string, unknown>;
      const item = { template_id: `tpl-${experimentTemplates.length + 1}`, title: payload.title || 'template', template_type: payload.template_type || 'research', payload: payload.payload || {} };
      experimentTemplates.unshift(item as any);
      return json(item);
    }
    if (path === '/api/crypto/research-preview') {
      return json({ dataset_id: 'ds-1', estimated_artifacts: 4, estimated_llm_calls: 12, dependencies: { dataset_exists: true, materializations: true, data_quality_reports: true } });
    }
    if (path === '/api/crypto/factor-proposals' && method === 'GET') {
      return json(factorProposals);
    }
    if (path === '/api/crypto/factor-proposals' && method === 'POST') {
      const payload = request.postDataJSON() as Record<string, unknown>;
      const item = { proposal_id: `fp-${factorProposals.length + 1}`, title: payload.title || 'proposal', idea_text: payload.idea_text || '', symbolic_text: payload.symbolic_text || '', source: payload.source || 'manual', review_state: payload.review_state || 'draft', shortlist_state: 'candidate', quality_score: payload.quality_score || 0.5, expression_tree: { tokens: ['zscore', 'rank'] } };
      factorProposals.unshift(item as any);
      return json(item);
    }
    if (path === '/api/crypto/factor-orthogonalization') {
      return json({
        status: 'ok',
        labels: ['carry', 'momentum'],
        correlation_matrix: [[1, 0.42], [0.42, 1]],
        eigenvalues: [1.42, 0.58],
        explained_variance_ratio: [0.71, 0.29],
        scree_points: [{ component: 1, eigenvalue: 1.42, explained_variance_ratio: 0.71 }, { component: 2, eigenvalue: 0.58, explained_variance_ratio: 0.29 }],
        orthogonalized: [[0.4, 0.2, 0.1], [0.1, -0.2, 0.3]],
      });
    }
    if (path === '/api/crypto/config/schema') {
      return json({
        groups: [
          { group: 'llm', fields: [{ key: 'CHAT_MODEL', default: 'glm-5', secret: false }, { key: 'OPENAI_API_KEY', default: '', secret: true }] },
          { group: 'exchange', fields: [{ key: 'BINANCE_BASE_URL', default: 'https://demo-api.binance.com/api', secret: false }] },
          { group: 'infra', fields: [{ key: 'CRYPTO_POSTGRES_URL', default: 'postgresql://mock', secret: false }] },
          { group: 'safety', fields: [{ key: 'CRYPTO_LIVE_TRADING_ENABLED', default: 'false', secret: false }] },
        ],
      });
    }
    if (path === '/api/crypto/config' && method === 'GET') {
      return json({ values: { CHAT_MODEL: { value: 'glm-5' }, OPENAI_API_KEY: { value: 'sk-...1234' } } });
    }
    if (path === '/api/crypto/config' && method === 'PUT') {
      return json({ valid: true, updated: true });
    }
    if (path === '/api/crypto/config/validate') {
      return json({ valid: true, errors: [], suggestions: [] });
    }
    if (path === '/api/crypto/environment/status' || path === '/api/crypto/environment/verify') {
      return json({ status: 'ok', steps: [{ name: 'python', status: 'ok' }, { name: 'frontend', status: 'ok' }, { name: 'execution_safety', status: 'ok' }] });
    }
    return json([]);
  });

  await page.addInitScript(() => {
    window.localStorage.setItem('cryptoPlatformActiveTab', 'overview');
  });

  await page.goto('/#/CryptoPlatform');
  await expect(page.getByText('The Clinical Ledger')).toBeVisible();
  await navClick('Data Center');
  await expect(page.getByRole('button', { name: /Backfill/i })).toBeVisible();

  await navClick('Research Setup');
  await expect(page.getByText(/Runtime \/ Budget Estimator/i)).toBeVisible();
  await expect(page.getByText(/Split Validation/i)).toBeVisible();

  await navClick('Factor Lab');
  await expect(page.getByText('Factor Symbolic Editor', { exact: true })).toBeVisible();
  await expect(page.getByText('Candidate Factor Board', { exact: true })).toBeVisible();
  await expect(page.getByText(/Correlation Matrix \/ Scree \/ Orthogonal Basis/i)).toBeVisible();

  await navClick('Model Lab');
  await expect(page.getByText('Diagnostic Bench Control', { exact: true })).toBeVisible();
  await expect(page.getByText('QQ / ACF / PACF / Stationarity Bench', { exact: true })).toBeVisible();
  await expect(page.getByText('Distribution / Dependence / Tail / Robust Mean', { exact: true })).toBeVisible();

  await navClick('Paper Studio');
  await expect(page.getByText('Scientific Intake, Extraction Intent, and Proposal Pipeline', { exact: true })).toBeVisible();
  await expect(page.getByText('Source and Artifact Lineage', { exact: true })).toBeVisible();

  await navClick('Idea Studio');
  await page.getByRole('button', { name: /Run Loop/i }).click();
  await expect(page.getByText('Natural Language Hypothesis Pipeline and Linked Run Convergence', { exact: true })).toBeVisible();
  await expect(page.getByText(/Linked Run Details/i)).toBeVisible();
  await expect(page.getByRole('button', { name: /Open Linked Run/i }).first()).toBeVisible();

  await navClick('Loop Monitor');
  await expect(page.getByText('Operational Status', { exact: true })).toBeVisible();
  await expect(page.getByText('Task Queue and Recovery Controls', { exact: true })).toBeVisible();

  await navClick('Analysis Lab');
  await expect(page.getByText('Analysis Workbench', { exact: true })).toBeVisible();
  await expect(page.getByText('Comparison Studio', { exact: true })).toBeVisible();
  await expect(page.locator('summary').filter({ hasText: 'Decision Notebook' })).toBeVisible();
  await expect(page.getByText('Analysis Assistant', { exact: true })).toBeVisible();
  await expect(page.locator('.analysis-workbench')).not.toContainText('NO SELECTION');
  await expect(page.locator('.assistant-panel')).toContainText(/mixed|strong|weak/i);
  await page.locator('.selector-grid select').nth(1).selectOption('model_run');
  await page.locator('.analysis-workbench .tab-row button').filter({ hasText: 'MODEL' }).click();
  await expect(page.getByText('Model Diagnostics', { exact: true })).toBeVisible();
  await page.locator('.selector-grid select').nth(1).selectOption('execution_plan');
  await page.locator('.analysis-workbench .tab-row button').filter({ hasText: 'EXECUTION' }).click();
  await expect(page.getByText('Trade Quality', { exact: true })).toBeVisible();
  await expect(page.locator('.comparison-studio select').nth(1)).not.toHaveValue('');

  await navClick('Execution');
  await expect(page.getByRole('button', { name: /Approve/i })).toBeVisible();
  await expect(page.getByRole('button', { name: /Reject/i })).toBeVisible();

  await navClick('System Settings');
  await page.getByRole('button', { name: /Load Config/i }).click();
  await expect(page.getByRole('button', { name: /Save Config/i })).toBeVisible();
  await expect(page.getByText(/Model Routing Matrix/i)).toBeVisible();
  await expect(page.locator('body')).not.toContainText('sk-test-full-secret');
});
