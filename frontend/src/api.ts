import type {
  AnalysisConfig,
  AutoIngestItem,
  ByokConfig,
  CommentItem,
  DemoPackMeta,
  EvidenceResolution,
  LLMConfigStatus,
  ProjectBundle,
  ProjectMetrics,
  ProjectSummary,
  RefineSection,
} from './types';

const SESSION_STORAGE_KEY = 'insightbench_session_id';
const BYOK_STORAGE_KEY = 'insightbench_byok_config';

export function getSessionId(): string {
  let sid = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!sid) {
    sid = 'sess-' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
    localStorage.setItem(SESSION_STORAGE_KEY, sid);
  }
  return sid;
}

export function loadByokConfig(): ByokConfig {
  try {
    const raw = localStorage.getItem(BYOK_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      return {
        base_url: parsed.base_url || '',
        api_key: parsed.api_key || '',
        model: parsed.model || '',
      };
    }
  } catch {
    // ignore
  }
  return { base_url: '', api_key: '', model: '' };
}

export function saveByokConfig(cfg: ByokConfig): void {
  localStorage.setItem(BYOK_STORAGE_KEY, JSON.stringify(cfg));
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const byok = loadByokConfig();
  const h: Record<string, string> = {
    'X-Session-Id': getSessionId(),
    ...extra,
  };
  if (byok.api_key && byok.base_url) {
    h['X-LLM-Base-Url'] = byok.base_url;
    h['X-LLM-Api-Key'] = byok.api_key;
    if (byok.model) h['X-LLM-Model'] = byok.model;
  }
  return h;
}

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: authHeaders((init?.headers as Record<string, string>) || {}),
  });
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`;
    try {
      const body = await res.json();
      msg = body.detail || body.message || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

async function consumeSse(
  res: Response,
  onEvent: (eventName: string, data: Record<string, unknown>) => void,
) {
  if (!res.body) throw new Error('流式响应连接失败');
  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split('\n\n');
    buffer = blocks.pop() || '';
    for (const block of blocks) {
      const lines = block.split('\n');
      let evName = 'message';
      let dataStr = '';
      for (const ln of lines) {
        if (ln.startsWith('event:')) evName = ln.slice(6).trim();
        else if (ln.startsWith('data:')) dataStr += ln.slice(5).trim();
      }
      if (!dataStr) continue;
      try {
        onEvent(evName, JSON.parse(dataStr));
      } catch {
        // ignore malformed chunk
      }
    }
  }
}

export const api = {
  getLlmConfig: () => reqJson<LLMConfigStatus>('/api/config/llm'),

  testLlm: (cfg: ByokConfig) =>
    reqJson<{ ok: boolean; reply?: string; error?: string; model?: string }>('/api/config/llm/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cfg),
    }),

  getBookmarklet: () => {
    const origin = typeof window !== 'undefined' ? encodeURIComponent(window.location.origin) : '';
    return reqJson<{ origin: string; bookmarklet_uri: string; source_code: string; instructions: string[] }>(
      `/api/bookmarklet?origin=${origin}`,
    );
  },

  listDemoPacks: () => reqJson<{ packs: DemoPackMeta[] }>('/api/demo-packs'),

  createFromDemo: (demoId: string) =>
    reqJson<{ demo_id: string; bundle: ProjectBundle }>(`/api/projects/from-demo/${encodeURIComponent(demoId)}`, {
      method: 'POST',
    }),

  listProjects: () => reqJson<{ projects: ProjectSummary[] }>('/api/projects'),

  getProject: (id: string) => reqJson<ProjectBundle>(`/api/projects/${id}`),

  createProject: (payload: { name: string; category: string; brand_name: string; description?: string }) =>
    reqJson<ProjectBundle>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  cloneProject: (id: string, name?: string) =>
    reqJson<ProjectBundle>(`/api/projects/${id}/clone`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),

  deleteProject: (id: string) =>
    reqJson<{ deleted: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),

  ingestAuto: async (
    projectId: string,
    payload: {
      files?: File[];
      raw_text?: string;
      source_name?: string;
      platform_hint?: string;
      sample_group?: string;
    },
  ) => {
    const fd = new FormData();
    (payload.files || []).forEach((f) => fd.append('files', f));
    if (payload.raw_text) fd.append('raw_text', payload.raw_text);
    if (payload.source_name) fd.append('source_name', payload.source_name);
    if (payload.platform_hint) fd.append('platform_hint', payload.platform_hint);
    if (payload.sample_group) fd.append('sample_group', payload.sample_group);
    return reqJson<{ items: AutoIngestItem[]; bundle: ProjectBundle }>(`/api/projects/${projectId}/ingest/auto`, {
      method: 'POST',
      body: fd,
    });
  },

  deleteReport: (projectId: string, reportId: string) =>
    reqJson<{ deleted: boolean; bundle: ProjectBundle }>(`/api/projects/${projectId}/reports/${reportId}`, {
      method: 'DELETE',
    }),

  deleteCommentSource: (projectId: string, sourceId: string) =>
    reqJson<{ deleted: boolean; bundle: ProjectBundle }>(`/api/projects/${projectId}/comment-sources/${sourceId}`, {
      method: 'DELETE',
    }),

  listComments: (
    projectId: string,
    params: { sample_group?: string; label?: string; topic?: string; search?: string; sort?: string; limit?: number; offset?: number },
  ) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') sp.set(k, String(v));
    });
    return reqJson<{ total: number; items: CommentItem[] }>(`/api/projects/${projectId}/comments?${sp.toString()}`);
  },

  reviewComment: (projectId: string, commentId: string, human_label: string | null, human_note: string) =>
    reqJson<{ ok: boolean; bundle: ProjectBundle }>(`/api/projects/${projectId}/comments/${commentId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ human_label, human_note }),
    }),

  updateSourceGroup: (projectId: string, sourceId: string, sample_group: string) =>
    reqJson<{ ok: boolean; bundle: ProjectBundle }>(`/api/projects/${projectId}/comment-sources/${sourceId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sample_group }),
    }),

  recomputeAnalysis: (
    projectId: string,
    payload: Partial<AnalysisConfig> & { simulate?: boolean },
  ) =>
    reqJson<{ simulated: boolean; analysis_config: AnalysisConfig; metrics: ProjectMetrics }>(
      `/api/projects/${projectId}/analysis/recompute`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),

  calibrate: (projectId: string) =>
    reqJson<{ warnings: unknown[]; bundle?: ProjectBundle }>(`/api/projects/${projectId}/calibrate`, { method: 'POST' }),

  generateStrategy: (projectId: string, focus_instruction: string) =>
    reqJson<{ ok: boolean; summary: string; bundle: ProjectBundle }>(`/api/projects/${projectId}/strategy/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ focus_instruction }),
    }),

  refineStrategy: (projectId: string, section: RefineSection, instruction: string) =>
    reqJson<{ ok: boolean; section: string; summary: string; bundle: ProjectBundle }>(
      `/api/projects/${projectId}/strategy/refine`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ section, instruction }),
      },
    ),

  streamAutopilot: async (
    projectId: string,
    handlers: {
      onStepStart?: (ev: { step: number; key: string; title: string }) => void;
      onStepDone?: (ev: { step: number; key: string; summary: string }) => void;
      onDone?: (ev: { ok: boolean; summary: string; bundle: ProjectBundle }) => void;
      onError?: (msg: string) => void;
    },
  ) => {
    const res = await fetch(`/api/projects/${projectId}/autopilot`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
    });
    if (!res.ok) {
      let msg = `自动分析启动失败 (${res.status})`;
      try {
        const j = await res.json();
        msg = j.detail || msg;
      } catch {
        // ignore
      }
      handlers.onError?.(msg);
      return;
    }
    await consumeSse(res, (evName, data) => {
      if (evName === 'step_start') handlers.onStepStart?.(data as { step: number; key: string; title: string });
      else if (evName === 'step_done') handlers.onStepDone?.(data as { step: number; key: string; summary: string });
      else if (evName === 'done') handlers.onDone?.(data as { ok: boolean; summary: string; bundle: ProjectBundle });
      else if (evName === 'error') handlers.onError?.(String(data.message || '自动分析出错'));
    });
  },

  resolveEvidence: (projectId: string, code: string) =>
    reqJson<EvidenceResolution>(`/api/projects/${projectId}/evidence/${encodeURIComponent(code)}`),

  getReportPreview: (projectId: string, includeAudit: boolean) =>
    reqJson<{ markdown: string }>(`/api/projects/${projectId}/report-preview?include_audit=${includeAudit}`),

  downloadExport: async (projectId: string, fmt: 'docx' | 'md', includeAudit: boolean) => {
    const res = await fetch(`/api/projects/${projectId}/export?fmt=${fmt}&include_audit=${includeAudit}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw new Error('报告导出失败');
    const blob = await res.blob();
    const cd = res.headers.get('content-disposition') || '';
    let filename = `商业洞察报告.${fmt}`;
    const mStar = cd.match(/filename\*=UTF-8''([^;]+)/i);
    const mPlain = cd.match(/filename="?([^";]+)"?/i);
    if (mStar) filename = decodeURIComponent(mStar[1]);
    else if (mPlain) filename = mPlain[1];
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  streamChat: async (
    projectId: string,
    message: string,
    handlers: {
      onToolStart?: (ev: { name: string; args?: Record<string, unknown>; label?: string }) => void;
      onToolResult?: (ev: { name: string; status: string; summary: string; canvas_refresh?: boolean; simulated_patch?: { analysis_config: AnalysisConfig; metrics: ProjectMetrics } }) => void;
      onCanvasRefresh?: (ev: { source_tool: string; simulated_patch?: { analysis_config: AnalysisConfig; metrics: ProjectMetrics } }) => void;
      onMessage?: (ev: { content: string }) => void;
      onDone?: (ev: { content: string; tool_calls: { name: string; status: 'done' | 'error'; summary: string }[]; simulated_patch?: { analysis_config: AnalysisConfig; metrics: ProjectMetrics } }) => void;
      onError?: (msg: string) => void;
    },
  ) => {
    const res = await fetch(`/api/projects/${projectId}/chat`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ message }),
    });
    if (!res.ok || !res.body) {
      handlers.onError?.('对话流连接失败');
      return;
    }
    await consumeSse(res, (evName, parsed) => {
      if (evName === 'tool_start') handlers.onToolStart?.(parsed as never);
      else if (evName === 'tool_result') handlers.onToolResult?.(parsed as never);
      else if (evName === 'canvas_refresh') handlers.onCanvasRefresh?.(parsed as never);
      else if (evName === 'message') handlers.onMessage?.(parsed as never);
      else if (evName === 'done') handlers.onDone?.(parsed as never);
      else if (evName === 'error') handlers.onError?.(String(parsed.message || '执行出错'));
    });
  },
};
