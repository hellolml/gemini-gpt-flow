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
}

interface ResolvedPhase {
  phase: string;
  model: string;
  model_source: string;
  reasoning_effort: string;
  reasoning_effort_source: string;
  max_review_rounds: number;
  codex_flags_shell: string;
}

interface StatePayload {
  userConfigPath: string;
  userConfigExists: boolean;
  repoConfigPath?: string | null;
  repoConfigExists?: boolean;
  config: FlowConfig;
  codexCliDefaults: {
    exists: boolean;
    path: string;
    model: string | null;
    reasoning_effort: string | null;
  };
  envOverrides: Record<string, string>;
  warnings: string[];
  resolved: {
    review: ResolvedPhase;
    exec: ResolvedPhase;
    diffReview: ResolvedPhase;
  };
  savedPath?: string;
}

const EFFORT_OPTIONS = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'xhigh', label: 'XHigh' },
  { value: 'auto', label: 'Auto' },
];

const MODEL_PRESETS = ['gpt-6.2-sol', 'gpt-5.4', 'gpt-5.3-codex', 'auto'];

let currentState: StatePayload | null = null;
let form: FlowConfig = {
  model: 'gpt-6.2-sol',
  reasoning_effort: 'xhigh',
  max_review_rounds: 3,
  review: { model: '', reasoning_effort: '' },
  exec: { model: '', reasoning_effort: '' },
  extra_args: [],
};
let stageExpanded = false;
let isDirty = false;
let isSaving = false;
let toastTimer: number | null = null;

const app = new App({ name: 'Gemini × GPT Flow Settings', version: '0.3.0' }, {});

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
  parts.push('--ephemeral', '--color never');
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

function syncFormToDom() {
  ($('modelInput') as HTMLInputElement).value = form.model;
  $('roundsValue').textContent = String(form.max_review_rounds);
  ($('reviewModelInput') as HTMLInputElement).value = form.review.model;
  ($('reviewEffortSelect') as HTMLSelectElement).value = form.review.reasoning_effort;
  ($('execModelInput') as HTMLInputElement).value = form.exec.model;
  ($('execEffortSelect') as HTMLSelectElement).value = form.exec.reasoning_effort;
  ($('extraArgsInput') as HTMLInputElement).value = form.extra_args.join(' ');

  const hasStageOverride = Boolean(
    form.review.model || form.review.reasoning_effort || form.exec.model || form.exec.reasoning_effort,
  );
  if (hasStageOverride) stageExpanded = true;
  $('stagePanel').classList.toggle('hidden', !stageExpanded);
  $('stageToggle').setAttribute('aria-expanded', String(stageExpanded));
  $('stageToggleLabel').textContent = stageExpanded ? '收起分阶段设置' : '展开分阶段覆盖（可选）';

  renderModelChips();
  renderEffortSegment();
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

function wireEvents() {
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
    $('stageToggleLabel').textContent = stageExpanded ? '收起分阶段设置' : '展开分阶段覆盖（可选）';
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

  // One-click presets
  $('presetStrict').addEventListener('click', () => {
    form.model = 'gpt-6.2-sol';
    form.reasoning_effort = 'xhigh';
    form.max_review_rounds = 3;
    form.review = { model: '', reasoning_effort: '' };
    form.exec = { model: '', reasoning_effort: '' };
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
}

// Register handlers BEFORE connect() so no initial notification is missed
app.ontoolresult = (result) => {
  const data = (result as { structuredContent?: StatePayload })?.structuredContent;
  if (data) applyState(data);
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
