import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from '@modelcontextprotocol/ext-apps';

interface StageConfig {
  model: string;
  reasoning_effort: string;
}

interface FlowConfig {
  model: string;
  reasoning_effort: string;
  max_review_rounds: number;
  review: StageConfig;
  exec: StageConfig;
  extra_args: string[];
  review_lenses: string[];
  custom_review_rules: string[];
  safety: {
    auto_snapshot: boolean;
    isolation_mode: 'in_place' | 'worktree';
  };
  session: {
    persistent: boolean;
  };
  routing: {
    enabled: boolean;
    frontend_owner: string;
    backend_owner: string;
  };
  history: {
    enabled: boolean;
    max_entries: number;
  };
}

interface StatePayload {
  userConfigPath: string;
  userConfigExists: boolean;
  config: FlowConfig;
  codexCliDefaults: {
    exists: boolean;
    path: string;
    model: string | null;
    reasoning_effort: string | null;
  };
  envOverrides: Record<string, string>;
  initialTab?: 'settings' | 'history' | 'doctor';
  savedPath?: string;
}

interface RunMeta {
  run_id: string;
  created_at: string;
  mode: string;
  repo: string;
  repo_name: string;
  title: string;
  status: string;
  model: string;
  reasoning_effort: string;
  review_rounds: number;
  duration_seconds: number | null;
  verified_issues: number | null;
  filtered_false_positives: number | null;
  session_id: string;
  has_plan: boolean;
  has_gemini_review: boolean;
  has_codex_review: boolean;
  has_snapshot: boolean;
  summary: string;
}

interface RunDetail {
  meta: RunMeta;
  plan_md: string | null;
  gemini_review_md: string | null;
  codex_review_md: string | null;
  resume_command: string | null;
}

interface DoctorCheck {
  id: string;
  title: string;
  status: 'ok' | 'warn' | 'error';
  summary: string;
  hint: string;
}

interface DoctorResult {
  overall: 'ok' | 'warn' | 'error';
  counts: { ok: number; warn: number; error: number };
  checks: DoctorCheck[];
}

const EFFORT_OPTIONS = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'xhigh', label: 'XHigh' },
  { value: 'auto', label: 'Auto' },
];

const MODEL_PRESETS = ['gpt-6.2-sol', 'gpt-5.4', 'gpt-5.3-codex', 'auto'];

const LENS_OPTIONS = [
  { key: 'security', label: '安全与鉴权', desc: '越权、注入、敏感泄露' },
  { key: 'concurrency', label: '并发与幂等', desc: '竞态、锁、事务一致性' },
  { key: 'db_migration', label: '数据库迁移', desc: '锁表、双写兼容、回滚' },
  { key: 'api_compat', label: 'API 兼容性', desc: '字段契约、向后兼容' },
  { key: 'performance', label: '性能与资源', desc: 'N+1、内存/连接泄漏' },
];

const MODE_LABELS: Record<string, string> = {
  'full-loop': '完整闭环',
  'direct-review': '直通 · 红队审查',
  'direct-plan-exec': '直通 · 先审后执行',
  'direct-exec': '直通 · 纯执行',
  'direct-rescue': '直通 · 救急诊断',
};

let currentState: StatePayload | null = null;
let activeTab: 'settings' | 'history' | 'doctor' = 'settings';
let stageExpanded = false;
let isDirty = false;
let isSaving = false;
let toastTimer: number | null = null;
let loadedHistory = false;
let loadedDoctor = false;
let selectedDetail: RunDetail | null = null;
let activeDocTab: 'gemini' | 'plan' | 'codex' = 'gemini';

let form: FlowConfig = {
  model: 'gpt-6.2-sol',
  reasoning_effort: 'xhigh',
  max_review_rounds: 3,
  review: { model: '', reasoning_effort: '' },
  exec: { model: '', reasoning_effort: '' },
  extra_args: [],
  review_lenses: [],
  custom_review_rules: [],
  safety: { auto_snapshot: true, isolation_mode: 'in_place' },
  session: { persistent: false },
  routing: { enabled: false, frontend_owner: 'gemini', backend_owner: 'codex' },
  history: { enabled: true, max_entries: 50 },
};

const app = new App({ name: 'Gemini × GPT Flow', version: '0.4.0' }, {});
const $ = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;

function showToast(message: string, kind: 'ok' | 'err' | 'info' = 'ok') {
  const el = $('toast');
  el.textContent = message;
  el.className = `toast show ${kind}`;
  if (toastTimer) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    el.className = 'toast';
  }, 2600);
}

function setDirty(dirty: boolean) {
  isDirty = dirty;
  const badge = $('dirtyBadge');
  badge.textContent = dirty ? '未保存更改' : '已同步';
  badge.className = `status-pill ${dirty ? 'dirty' : 'synced'}`;
  ($('saveBtn') as HTMLButtonElement).disabled = isSaving;
}

function switchTab(tab: 'settings' | 'history' | 'doctor') {
  activeTab = tab;
  (['settings', 'history', 'doctor'] as const).forEach((t) => {
    $(`tabBtn-${t}`).classList.toggle('active', t === tab);
    $(`tabPane-${t}`).classList.toggle('hidden', t !== tab);
  });
  if (tab === 'history' && !loadedHistory) {
    void fetchHistory();
  }
  if (tab === 'doctor' && !loadedDoctor) {
    void runDoctorCheck(false);
  }
}

function buildLocalFlags(phase: 'review' | 'exec'): string {
  const stage = form[phase];
  const model = (stage.model || form.model || 'gpt-6.2-sol').trim();
  const effort = (stage.reasoning_effort || form.reasoning_effort || 'xhigh').trim();
  const sandbox = phase === 'review' ? 'read-only' : 'workspace-write';

  const parts: string[] = ['codex exec', '-C "<repo>"', `-s ${sandbox}`];
  if (model.toLowerCase() !== 'auto' && model.toLowerCase() !== 'default') {
    parts.push(`-m ${model}`);
  }
  if (effort.toLowerCase() !== 'auto' && effort.toLowerCase() !== 'default') {
    parts.push(`-c 'model_reasoning_effort="${effort}"'`);
  }
  if (!form.session.persistent) {
    parts.push('--ephemeral');
  }
  parts.push('--color never');
  if (form.extra_args.length > 0) {
    parts.push(...form.extra_args);
  }
  return parts.join(' ');
}

function renderPreview() {
  $('previewReview').textContent = buildLocalFlags('review');
  $('previewExec').textContent = buildLocalFlags('exec');
}

function renderModelChips() {
  const wrap = $('modelChips');
  wrap.innerHTML = '';
  for (const preset of MODEL_PRESETS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `chip ${form.model === preset ? 'active' : ''}`;
    btn.textContent = preset === 'auto' ? 'auto (跟随 Codex)' : preset;
    btn.addEventListener('click', () => {
      form.model = preset;
      ($('modelInput') as HTMLInputElement).value = preset;
      renderModelChips();
      renderPreview();
      setDirty(true);
    });
    wrap.appendChild(btn);
  }
}

function renderEffortSegment() {
  const wrap = $('effortSegment');
  wrap.innerHTML = '';
  for (const opt of EFFORT_OPTIONS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `seg-btn ${form.reasoning_effort.toLowerCase() === opt.value ? 'active' : ''}`;
    btn.textContent = opt.label;
    btn.addEventListener('click', () => {
      form.reasoning_effort = opt.value;
      renderEffortSegment();
      renderPreview();
      setDirty(true);
    });
    wrap.appendChild(btn);
  }
}

function renderLensChips() {
  const wrap = $('lensChips');
  wrap.innerHTML = '';
  for (const item of LENS_OPTIONS) {
    const active = form.review_lenses.includes(item.key);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `lens-chip ${active ? 'active' : ''}`;
    btn.title = item.desc;
    const titleSpan = document.createElement('span');
    titleSpan.className = 'lens-name';
    titleSpan.textContent = item.label;
    const descSpan = document.createElement('span');
    descSpan.className = 'lens-desc';
    descSpan.textContent = item.desc;
    btn.appendChild(titleSpan);
    btn.appendChild(descSpan);
    btn.addEventListener('click', () => {
      if (form.review_lenses.includes(item.key)) {
        form.review_lenses = form.review_lenses.filter((k) => k !== item.key);
      } else {
        form.review_lenses = [...form.review_lenses, item.key];
      }
      renderLensChips();
      setDirty(true);
    });
    wrap.appendChild(btn);
  }
}

function syncFormToDom() {
  ($('modelInput') as HTMLInputElement).value = form.model;
  $('roundsValue').textContent = String(form.max_review_rounds);
  ($('reviewModelInput') as HTMLInputElement).value = form.review.model;
  ($('reviewEffortSelect') as HTMLSelectElement).value = form.review.reasoning_effort;
  ($('execModelInput') as HTMLInputElement).value = form.exec.model;
  ($('execEffortSelect') as HTMLSelectElement).value = form.exec.reasoning_effort;
  ($('extraArgsInput') as HTMLInputElement).value = form.extra_args.join(' ');
  ($('customRulesInput') as HTMLTextAreaElement).value = form.custom_review_rules.join('\n');

  ($('autoSnapshotToggle') as HTMLInputElement).checked = form.safety.auto_snapshot;
  ($('isolationSelect') as HTMLSelectElement).value = form.safety.isolation_mode;
  ($('persistentToggle') as HTMLInputElement).checked = form.session.persistent;
  ($('routingToggle') as HTMLInputElement).checked = form.routing.enabled;

  const hasStageOverride = Boolean(
    form.review.model || form.review.reasoning_effort || form.exec.model || form.exec.reasoning_effort,
  );
  if (hasStageOverride) stageExpanded = true;
  $('stagePanel').classList.toggle('hidden', !stageExpanded);
  $('stageToggle').setAttribute('aria-expanded', String(stageExpanded));
  $('stageToggleLabel').textContent = stageExpanded ? '收起分阶段与附加参数' : '展开分阶段覆盖 & 附加参数';

  renderModelChips();
  renderEffortSegment();
  renderLensChips();
  renderPreview();
}

function applyState(payload: StatePayload) {
  currentState = payload;
  form = {
    model: payload.config.model,
    reasoning_effort: payload.config.reasoning_effort,
    max_review_rounds: payload.config.max_review_rounds,
    review: { ...payload.config.review },
    exec: { ...payload.config.exec },
    extra_args: [...payload.config.extra_args],
    review_lenses: [...(payload.config.review_lenses || [])],
    custom_review_rules: [...(payload.config.custom_review_rules || [])],
    safety: { ...(payload.config.safety || { auto_snapshot: true, isolation_mode: 'in_place' }) },
    session: { ...(payload.config.session || { persistent: false }) },
    routing: { ...(payload.config.routing || { enabled: false, frontend_owner: 'gemini', backend_owner: 'codex' }) },
    history: { ...(payload.config.history || { enabled: true, max_entries: 50 }) },
  };

  $('configPath').textContent = payload.userConfigPath;

  const codexMeta = $('codexDefaultMeta');
  if (payload.codexCliDefaults.exists) {
    const m = payload.codexCliDefaults.model || '默认';
    const e = payload.codexCliDefaults.reasoning_effort || '默认';
    codexMeta.textContent = `本机 Codex 默认：${m} · ${e}`;
  } else {
    codexMeta.textContent = '未检测到 ~/.codex/config.toml';
  }

  const envBanner = $('envBanner');
  const envKeys = Object.keys(payload.envOverrides || {});
  if (envKeys.length > 0) {
    envBanner.classList.remove('hidden');
    envBanner.textContent = `当前存在更高优先级环境变量覆盖：${envKeys.join(', ')}`;
  } else {
    envBanner.classList.add('hidden');
  }

  syncFormToDom();
  setDirty(false);

  if (payload.initialTab && payload.initialTab !== activeTab) {
    switchTab(payload.initialTab);
  }
}

async function fetchConfig() {
  try {
    const res = await app.callServerTool({ name: 'get_config', arguments: {} });
    const data = (res as { structuredContent?: StatePayload })?.structuredContent;
    if (data) applyState(data);
  } catch (err) {
    showToast(`读取配置失败：${String(err)}`, 'err');
  }
}

async function saveConfig(reset = false) {
  if (isSaving) return;
  isSaving = true;
  ($('saveBtn') as HTMLButtonElement).disabled = true;
  $('saveBtn').textContent = reset ? '恢复中...' : '保存中...';

  try {
    const args = reset
      ? { scope: 'user', reset: true }
      : {
          scope: 'user',
          model: form.model.trim() || 'gpt-6.2-sol',
          reasoning_effort: form.reasoning_effort || 'xhigh',
          max_review_rounds: form.max_review_rounds,
          review_model: form.review.model.trim(),
          review_effort: form.review.reasoning_effort,
          exec_model: form.exec.model.trim(),
          exec_effort: form.exec.reasoning_effort,
          extra_args: ($('extraArgsInput') as HTMLInputElement).value.trim(),
          review_lenses: form.review_lenses,
          custom_review_rules: ($('customRulesInput') as HTMLTextAreaElement).value,
          auto_snapshot: form.safety.auto_snapshot,
          isolation_mode: form.safety.isolation_mode,
          persistent_session: form.session.persistent,
          routing_enabled: form.routing.enabled,
        };

    const res = await app.callServerTool({ name: 'save_config', arguments: args });
    const typed = res as { isError?: boolean; content?: Array<{ text?: string }>; structuredContent?: StatePayload };
    if (typed?.isError) {
      showToast(typed.content?.[0]?.text || '保存失败', 'err');
    } else if (typed?.structuredContent) {
      applyState(typed.structuredContent);
      showToast(reset ? '已恢复默认配置' : '配置已保存并立即生效 ✓', 'ok');
    }
  } catch (err) {
    showToast(`保存失败：${String(err)}`, 'err');
  } finally {
    isSaving = false;
    $('saveBtn').textContent = '保存配置';
    ($('saveBtn') as HTMLButtonElement).disabled = false;
  }
}

// --- History Tab ---
function renderRunDoc() {
  if (!selectedDetail) return;
  const contentEl = $('detailContent');
  (['gemini', 'plan', 'codex'] as const).forEach((k) => {
    $(`docTab-${k}`).classList.toggle('active', k === activeDocTab);
  });
  const map = {
    gemini: selectedDetail.gemini_review_md || '（本次任务未记录 Gemini 人话转译文档）',
    plan: selectedDetail.plan_md || '（本次任务未记录 codex-plan.md）',
    codex: selectedDetail.codex_review_md || '（本次任务未记录 Codex 原始审稿）',
  };
  contentEl.textContent = map[activeDocTab];
}

async function openRunDetail(runId: string) {
  try {
    const res = await app.callServerTool({ name: 'get_run_detail', arguments: { run_id: runId } });
    const detail = (res as { structuredContent?: RunDetail })?.structuredContent;
    if (!detail) return;
    selectedDetail = detail;
    $('historyDetail').classList.remove('hidden');
    $('detailTitle').textContent = detail.meta.title || detail.meta.run_id;
    $('detailSub').textContent = `${MODE_LABELS[detail.meta.mode] || detail.meta.mode} · ${detail.meta.repo_name || '-'} · ${detail.meta.model || '-'} ${detail.meta.reasoning_effort || ''}`;

    const resumeBox = $('detailResumeBox');
    if (detail.resume_command) {
      resumeBox.classList.remove('hidden');
      $('detailResumeCmd').textContent = detail.resume_command;
    } else {
      resumeBox.classList.add('hidden');
    }

    activeDocTab = detail.gemini_review_md ? 'gemini' : detail.plan_md ? 'plan' : 'codex';
    renderRunDoc();
  } catch (err) {
    showToast(`读取任务详情失败：${String(err)}`, 'err');
  }
}

async function fetchHistory() {
  const listEl = $('historyList');
  listEl.textContent = '正在读取运行看板...';
  try {
    const modeFilter = ($('historyModeFilter') as HTMLSelectElement).value;
    const args: Record<string, unknown> = { limit: 30 };
    if (modeFilter) args.mode = modeFilter;
    const res = await app.callServerTool({ name: 'list_runs', arguments: args });
    const data = (res as { structuredContent?: { runs: RunMeta[]; total: number; historyDir: string } })?.structuredContent;
    loadedHistory = true;
    listEl.innerHTML = '';

    if (!data || data.runs.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'empty-box';
      empty.textContent = '暂无运行记录。完成一次 @gemini-gpt-flow 或「让 Codex 帮我...」任务后将自动记录到这里。';
      listEl.appendChild(empty);
      return;
    }

    for (const run of data.runs) {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'run-card';

      const top = document.createElement('div');
      top.className = 'run-top';
      const title = document.createElement('span');
      title.className = 'run-title';
      title.textContent = run.title || run.run_id;
      const modeBadge = document.createElement('span');
      modeBadge.className = 'run-badge';
      modeBadge.textContent = MODE_LABELS[run.mode] || run.mode;
      top.appendChild(title);
      top.appendChild(modeBadge);

      const meta = document.createElement('div');
      meta.className = 'run-meta';
      const parts = [
        run.repo_name || '-',
        `${run.model || '-'} ${run.reasoning_effort || ''}`.trim(),
      ];
      if (run.review_rounds) parts.push(`${run.review_rounds} 轮`);
      if (run.duration_seconds != null) parts.push(`${Math.round(run.duration_seconds)}s`);
      if (run.verified_issues != null || run.filtered_false_positives != null) {
        parts.push(`实锤 ${run.verified_issues ?? 0} / 过滤误报 ${run.filtered_false_positives ?? 0}`);
      }
      if (run.has_snapshot) parts.push('含快照');
      if (run.session_id) parts.push('可续传');
      meta.textContent = parts.join(' · ');

      card.appendChild(top);
      card.appendChild(meta);
      card.addEventListener('click', () => void openRunDetail(run.run_id));
      listEl.appendChild(card);
    }
  } catch (err) {
    listEl.textContent = `加载运行看板失败：${String(err)}`;
  }
}

// --- Doctor Tab ---
async function runDoctorCheck(checkNetwork: boolean) {
  const wrap = $('doctorResults');
  const summary = $('doctorOverall');
  summary.className = 'doctor-overall';
  summary.textContent = '正在执行环境体检...';
  wrap.innerHTML = '';

  try {
    const res = await app.callServerTool({
      name: 'run_doctor',
      arguments: { check_network: checkNetwork },
    });
    const data = (res as { structuredContent?: DoctorResult })?.structuredContent;
    loadedDoctor = true;
    if (!data) return;

    const labelMap = { ok: '环境健康 ✓', warn: '存在提醒项 !', error: '发现阻断问题 ✗' };
    summary.className = `doctor-overall ${data.overall}`;
    summary.textContent = `${labelMap[data.overall]}（通过 ${data.counts.ok} · 提醒 ${data.counts.warn} · 错误 ${data.counts.error}）`;

    for (const chk of data.checks) {
      const card = document.createElement('div');
      card.className = `doc-card ${chk.status}`;

      const head = document.createElement('div');
      head.className = 'doc-head';
      const title = document.createElement('span');
      title.className = 'doc-title';
      title.textContent = chk.title;
      const st = document.createElement('span');
      st.className = `doc-pill ${chk.status}`;
      st.textContent = chk.status.toUpperCase();
      head.appendChild(title);
      head.appendChild(st);

      const desc = document.createElement('div');
      desc.className = 'doc-desc';
      desc.textContent = chk.summary;

      card.appendChild(head);
      card.appendChild(desc);

      if (chk.hint) {
        const hint = document.createElement('div');
        hint.className = 'doc-hint';
        hint.textContent = `建议：${chk.hint}`;
        card.appendChild(hint);
      }
      wrap.appendChild(card);
    }
  } catch (err) {
    summary.className = 'doctor-overall error';
    summary.textContent = `体检执行失败：${String(err)}`;
  }
}

function wireEvents() {
  $('tabBtn-settings').addEventListener('click', () => switchTab('settings'));
  $('tabBtn-history').addEventListener('click', () => switchTab('history'));
  $('tabBtn-doctor').addEventListener('click', () => switchTab('doctor'));

  $('modelInput').addEventListener('input', (e) => {
    form.model = (e.target as HTMLInputElement).value;
    renderModelChips();
    renderPreview();
    setDirty(true);
  });

  $('roundsMinus').addEventListener('click', () => {
    if (form.max_review_rounds > 1) {
      form.max_review_rounds -= 1;
      $('roundsValue').textContent = String(form.max_review_rounds);
      setDirty(true);
    }
  });

  $('roundsPlus').addEventListener('click', () => {
    if (form.max_review_rounds < 6) {
      form.max_review_rounds += 1;
      $('roundsValue').textContent = String(form.max_review_rounds);
      setDirty(true);
    }
  });

  $('stageToggle').addEventListener('click', () => {
    stageExpanded = !stageExpanded;
    $('stagePanel').classList.toggle('hidden', !stageExpanded);
    $('stageToggle').setAttribute('aria-expanded', String(stageExpanded));
    $('stageToggleLabel').textContent = stageExpanded ? '收起分阶段与附加参数' : '展开分阶段覆盖 & 附加参数';
  });

  $('reviewModelInput').addEventListener('input', (e) => {
    form.review.model = (e.target as HTMLInputElement).value;
    renderPreview();
    setDirty(true);
  });

  $('reviewEffortSelect').addEventListener('change', (e) => {
    form.review.reasoning_effort = (e.target as HTMLSelectElement).value;
    renderPreview();
    setDirty(true);
  });

  $('execModelInput').addEventListener('input', (e) => {
    form.exec.model = (e.target as HTMLInputElement).value;
    renderPreview();
    setDirty(true);
  });

  $('execEffortSelect').addEventListener('change', (e) => {
    form.exec.reasoning_effort = (e.target as HTMLSelectElement).value;
    renderPreview();
    setDirty(true);
  });

  $('extraArgsInput').addEventListener('input', (e) => {
    const raw = (e.target as HTMLInputElement).value.trim();
    form.extra_args = raw ? raw.split(/\s+/) : [];
    renderPreview();
    setDirty(true);
  });

  $('customRulesInput').addEventListener('input', (e) => {
    form.custom_review_rules = (e.target as HTMLTextAreaElement).value
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    setDirty(true);
  });

  $('autoSnapshotToggle').addEventListener('change', (e) => {
    form.safety.auto_snapshot = (e.target as HTMLInputElement).checked;
    setDirty(true);
  });

  $('isolationSelect').addEventListener('change', (e) => {
    form.safety.isolation_mode = (e.target as HTMLSelectElement).value as 'in_place' | 'worktree';
    setDirty(true);
  });

  $('persistentToggle').addEventListener('change', (e) => {
    form.session.persistent = (e.target as HTMLInputElement).checked;
    renderPreview();
    setDirty(true);
  });

  $('routingToggle').addEventListener('change', (e) => {
    form.routing.enabled = (e.target as HTMLInputElement).checked;
    setDirty(true);
  });

  $('presetStrict').addEventListener('click', () => {
    form.model = 'gpt-6.2-sol';
    form.reasoning_effort = 'xhigh';
    form.max_review_rounds = 3;
    form.review = { model: '', reasoning_effort: '' };
    form.exec = { model: '', reasoning_effort: '' };
    form.review_lenses = ['security', 'concurrency', 'api_compat'];
    syncFormToDom();
    setDirty(true);
    showToast('已套用「极致严谨」预设，点击保存生效', 'info');
  });

  $('presetBalanced').addEventListener('click', () => {
    form.model = 'gpt-6.2-sol';
    form.reasoning_effort = 'xhigh';
    form.max_review_rounds = 2;
    form.review = { model: '', reasoning_effort: 'xhigh' };
    form.exec = { model: '', reasoning_effort: 'high' };
    stageExpanded = true;
    syncFormToDom();
    setDirty(true);
    showToast('已套用「审核 XHigh · 执行 High」预设，点击保存生效', 'info');
  });

  $('presetAuto').addEventListener('click', () => {
    form.model = 'auto';
    form.reasoning_effort = 'auto';
    form.max_review_rounds = 3;
    form.review = { model: '', reasoning_effort: '' };
    form.exec = { model: '', reasoning_effort: '' };
    syncFormToDom();
    setDirty(true);
    showToast('已套用「跟随本机 Codex」预设，点击保存生效', 'info');
  });

  $('saveBtn').addEventListener('click', () => void saveConfig(false));
  $('resetBtn').addEventListener('click', () => void saveConfig(true));
  $('reloadBtn').addEventListener('click', () => void fetchConfig());

  // History controls
  $('historyRefreshBtn').addEventListener('click', () => void fetchHistory());
  $('historyModeFilter').addEventListener('change', () => void fetchHistory());
  $('closeDetailBtn').addEventListener('click', () => $('historyDetail').classList.add('hidden'));
  $('docTab-gemini').addEventListener('click', () => { activeDocTab = 'gemini'; renderRunDoc(); });
  $('docTab-plan').addEventListener('click', () => { activeDocTab = 'plan'; renderRunDoc(); });
  $('docTab-codex').addEventListener('click', () => { activeDocTab = 'codex'; renderRunDoc(); });

  // Doctor controls
  $('runDoctorBtn').addEventListener('click', () => {
    const net = ($('doctorNetworkCheck') as HTMLInputElement).checked;
    void runDoctorCheck(net);
  });
}

app.ontoolresult = (result) => {
  const data = (result as { structuredContent?: StatePayload })?.structuredContent;
  if (data && data.config) applyState(data);
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function boot() {
  wireEvents();
  syncFormToDom();
  try {
    await app.connect();
    const ctx = app.getHostContext();
    if (ctx?.theme) applyDocumentTheme(ctx.theme);
    if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
    if (!currentState) {
      await fetchConfig();
    }
  } catch (err) {
    showToast(`MCP 连接异常：${String(err)}`, 'err');
  }
}

void boot();
