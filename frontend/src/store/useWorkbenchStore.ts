import { create } from 'zustand';
import { api, loadByokConfig, saveByokConfig } from '../api';
import type {
  AnalysisConfig,
  AppScreen,
  AutoIngestItem,
  AutopilotStep,
  ByokConfig,
  CanvasTab,
  ChatMessage,
  DemoPackMeta,
  EvidenceResolution,
  LLMConfigStatus,
  ProjectBundle,
  ProjectMetrics,
  ProjectSummary,
  RefineSection,
  RightDrawerKind,
  ToolCallLog,
} from '../types';

export type ModalKind = null | 'newProject' | 'omniIngest' | 'llmSettings' | 'bookmarklet';

interface SimulatedState {
  analysis_config: AnalysisConfig;
  metrics: ProjectMetrics;
}

const DEFAULT_AUTOPILOT_STEPS: AutopilotStep[] = [
  { step: 1, key: 'reports', title: '研报页码锚点与定量论点提炼', status: 'pending' },
  { step: 2, key: 'topics', title: '专属痛点标签归纳与水军隔离计算', status: 'pending' },
  { step: 3, key: 'calibration', title: '6 项防幻觉口径体检', status: 'pending' },
  { step: 4, key: 'strategy', title: '生成循证画像、SWOT 与商业落地策略', status: 'pending' },
];

interface WorkbenchStore {
  screen: AppScreen;
  projects: ProjectSummary[];
  demoPacks: DemoPackMeta[];
  activeBundle: ProjectBundle | null;
  activeTab: CanvasTab;
  rightDrawer: RightDrawerKind;
  loading: boolean;
  toast: { type: 'info' | 'ok' | 'err'; text: string } | null;

  // Ephemeral simulation when tweaking switches on read-only showcase template
  simulated: SimulatedState | null;

  // Evidence slide-over state
  evidenceLoading: boolean;
  evidenceData: EvidenceResolution | null;
  evidenceError: string | null;

  // Ingestion & Autopilot state
  ingestBusy: boolean;
  lastIngestLog: AutoIngestItem[];
  autopilotBusy: boolean;
  autopilotSteps: AutopilotStep[];
  autopilotError: string | null;

  // Modals & LLM config
  modal: ModalKind;
  llmStatus: LLMConfigStatus | null;
  byok: ByokConfig;

  // Live streaming Copilot state
  chatBusy: boolean;
  liveMessages: ChatMessage[];
  pendingToolCalls: ToolCallLog[];

  // Navigation & Core Actions
  init: () => Promise<void>;
  goHub: () => void;
  setScreen: (s: AppScreen) => void;
  openProject: (id: string, forceScreen?: AppScreen) => Promise<void>;
  refreshActiveProject: () => Promise<void>;
  setActiveTab: (tab: CanvasTab) => void;
  openDrawer: (d: RightDrawerKind) => void;
  closeDrawer: () => void;
  setModal: (m: ModalKind) => void;
  showToast: (text: string, type?: 'info' | 'ok' | 'err') => void;

  // Project Lifecycle & Ingestion
  createNewProject: (payload: { name: string; category: string; brand_name: string; description?: string }) => Promise<ProjectBundle>;
  quickStartWithDrop: (files: File[], rawText?: string, sourceName?: string) => Promise<void>;
  startDemoPack: (demoId: string, autoRun?: boolean) => Promise<void>;
  cloneActiveProject: (customName?: string) => Promise<void>;
  deleteProjectById: (id: string) => Promise<void>;

  ingestAuto: (payload: { files?: File[]; raw_text?: string; source_name?: string; platform_hint?: string; sample_group?: string }) => Promise<AutoIngestItem[]>;
  deleteReportById: (reportId: string) => Promise<void>;
  deleteCommentSourceById: (sourceId: string) => Promise<void>;
  handleExternalBookmarkletPayload: (payload: Record<string, unknown>) => Promise<void>;

  // Autopilot & Strategy Refinement
  runAutopilot: () => Promise<void>;
  refineSection: (section: RefineSection, instruction: string) => Promise<boolean>;

  // White-box Recompute & Evidence
  recomputeSentiment: (patch: Partial<AnalysisConfig>) => Promise<void>;
  resetSimulation: () => void;
  openEvidence: (code: string) => Promise<void>;

  // Settings & Copilot
  updateByok: (cfg: ByokConfig) => Promise<void>;
  sendChat: (text: string) => Promise<void>;
}

export const useWorkbenchStore = create<WorkbenchStore>((set, get) => ({
  screen: 'hub',
  projects: [],
  demoPacks: [],
  activeBundle: null,
  activeTab: 'decision',
  rightDrawer: null,
  loading: true,
  toast: null,
  simulated: null,

  evidenceLoading: false,
  evidenceData: null,
  evidenceError: null,

  ingestBusy: false,
  lastIngestLog: [],
  autopilotBusy: false,
  autopilotSteps: DEFAULT_AUTOPILOT_STEPS,
  autopilotError: null,

  modal: null,
  llmStatus: null,
  byok: loadByokConfig(),

  chatBusy: false,
  liveMessages: [],
  pendingToolCalls: [],

  showToast: (text, type = 'info') => {
    set({ toast: { text, type } });
    setTimeout(() => {
      if (get().toast?.text === text) set({ toast: null });
    }, 4200);
  },

  init: async () => {
    set({ loading: true });
    try {
      const [projRes, llmRes, demoRes] = await Promise.all([
        api.listProjects(),
        api.getLlmConfig(),
        api.listDemoPacks().catch(() => ({ packs: [] })),
      ]);
      set({
        projects: projRes.projects,
        llmStatus: llmRes,
        demoPacks: demoRes.packs || [],
      });
    } catch (e: unknown) {
      get().showToast((e as Error).message || '初始化失败', 'err');
    } finally {
      set({ loading: false });
    }
  },

  goHub: () => {
    set({ screen: 'hub', rightDrawer: null, simulated: null, lastIngestLog: [], autopilotError: null });
    api.listProjects().then((res) => set({ projects: res.projects })).catch(() => {});
  },

  setScreen: (screen) => set({ screen }),

  openProject: async (id, forceScreen) => {
    set({ loading: true, simulated: null, rightDrawer: null, lastIngestLog: [], autopilotError: null });
    try {
      const bundle = await api.getProject(id);
      const hasStrategy = Boolean(bundle.project.strategy?.differentiated_strategy?.headline);
      const targetScreen: AppScreen = forceScreen || (bundle.project.is_template || hasStrategy ? 'workbench' : 'wizard');
      set({
        activeBundle: bundle,
        liveMessages: bundle.chats || [],
        pendingToolCalls: [],
        screen: targetScreen,
        activeTab: 'decision',
      });
    } catch (e: unknown) {
      get().showToast((e as Error).message || '加载项目失败', 'err');
    } finally {
      set({ loading: false });
    }
  },

  refreshActiveProject: async () => {
    const id = get().activeBundle?.project.id;
    if (!id) return;
    const [bundle, projRes] = await Promise.all([api.getProject(id), api.listProjects()]);
    set({
      activeBundle: bundle,
      projects: projRes.projects,
      liveMessages: bundle.chats || get().liveMessages,
    });
  },

  setActiveTab: (activeTab) => set({ activeTab }),
  openDrawer: (rightDrawer) => set({ rightDrawer }),
  closeDrawer: () => set({ rightDrawer: null }),
  setModal: (modal) => set({ modal }),

  createNewProject: async (payload) => {
    const bundle = await api.createProject(payload);
    const projRes = await api.listProjects();
    set({
      projects: projRes.projects,
      activeBundle: bundle,
      liveMessages: bundle.chats || [],
      simulated: null,
      modal: null,
      rightDrawer: null,
      lastIngestLog: [],
      autopilotSteps: DEFAULT_AUTOPILOT_STEPS,
      autopilotError: null,
      screen: 'wizard',
      activeTab: 'decision',
    });
    return bundle;
  },

  quickStartWithDrop: async (files, rawText, sourceName) => {
    const firstFile = files[0]?.name || sourceName || '快速商业洞察项目';
    const cleanStem = firstFile.replace(/\.[^.]+$/, '').slice(0, 28) || '新建商业洞察';
    try {
      await get().createNewProject({
        name: `${cleanStem} · 用户洞察`,
        brand_name: cleanStem,
        category: '通用消费品',
      });
      await get().ingestAuto({ files, raw_text: rawText, source_name: sourceName });
    } catch (e: unknown) {
      get().showToast((e as Error).message || '快速导入失败', 'err');
    }
  },

  startDemoPack: async (demoId, autoRun = true) => {
    set({ loading: true, autopilotError: null, lastIngestLog: [] });
    try {
      const res = await api.createFromDemo(demoId);
      const projRes = await api.listProjects();
      set({
        projects: projRes.projects,
        activeBundle: res.bundle,
        liveMessages: res.bundle.chats || [],
        simulated: null,
        rightDrawer: null,
        screen: 'wizard',
        activeTab: 'decision',
        loading: false,
      });
      if (autoRun) {
        await get().runAutopilot();
      } else {
        get().showToast(`已载入示例包「${res.bundle.project.name}」，点击下方即可一键运行自动分析`, 'ok');
      }
    } catch (e: unknown) {
      set({ loading: false });
      get().showToast((e as Error).message || '加载示例包失败', 'err');
    }
  },

  cloneActiveProject: async (customName) => {
    const cur = get().activeBundle?.project;
    if (!cur) return;
    const cloned = await api.cloneProject(cur.id, customName);
    const projRes = await api.listProjects();
    set({
      projects: projRes.projects,
      activeBundle: cloned,
      liveMessages: cloned.chats || [],
      simulated: null,
    });
    get().showToast(`已复制为你的专属项目「${cloned.project.name}」，现在可自由增补资料与改写策略`, 'ok');
  },

  deleteProjectById: async (id) => {
    await api.deleteProject(id);
    const projRes = await api.listProjects();
    set({ projects: projRes.projects });
    if (get().activeBundle?.project.id === id) {
      set({ activeBundle: null, screen: 'hub', rightDrawer: null });
    }
    get().showToast('已删除项目', 'info');
  },

  ingestAuto: async (payload) => {
    const bundle = get().activeBundle;
    if (!bundle) return [];
    if (bundle.project.is_template) {
      get().showToast('当前为官方样板间，请先点击顶部「复制为我的项目」再导入新资料', 'info');
      return [];
    }
    set({ ingestBusy: true });
    try {
      const res = await api.ingestAuto(bundle.project.id, payload);
      const projRes = await api.listProjects();
      set((s) => ({
        activeBundle: res.bundle,
        projects: projRes.projects,
        lastIngestLog: [...res.items, ...s.lastIngestLog].slice(0, 12),
      }));
      const okItems = res.items.filter((i) => i.kind !== 'error');
      const promoHit = res.items.some((i) => i.promo_warning);
      if (okItems.length > 0) {
        get().showToast(
          `已自动解析 ${okItems.length} 项资料` + (promoHit ? '（检测到疑似控评源，已自动隔离）' : ''),
          'ok',
        );
      } else if (res.items[0]) {
        get().showToast(res.items[0].reason, 'err');
      }
      return res.items;
    } catch (e: unknown) {
      get().showToast((e as Error).message || '资料解析失败', 'err');
      return [];
    } finally {
      set({ ingestBusy: false });
    }
  },

  deleteReportById: async (reportId) => {
    const bundle = get().activeBundle;
    if (!bundle) return;
    const res = await api.deleteReport(bundle.project.id, reportId);
    set({ activeBundle: res.bundle });
    get().showToast('已移除该研报文档', 'info');
  },

  deleteCommentSourceById: async (sourceId) => {
    const bundle = get().activeBundle;
    if (!bundle) return;
    const res = await api.deleteCommentSource(bundle.project.id, sourceId);
    set({ activeBundle: res.bundle });
    get().showToast('已移除该评论来源并重算统计', 'info');
  },

  handleExternalBookmarkletPayload: async (payload) => {
    const items = Array.isArray(payload.items) ? payload.items : [];
    if (items.length === 0) {
      get().showToast('接收到的小书签数据包为空，请先展开网页评论区再抓取', 'err');
      return;
    }
    const rawStr = JSON.stringify(payload);
    const title = String(payload.title || payload.source || '社媒抓评直传').slice(0, 48);
    const cur = get().activeBundle;
    if (cur && !cur.project.is_template && get().screen !== 'hub') {
      await get().ingestAuto({ raw_text: rawStr, source_name: title, platform_hint: String(payload.platform || '') });
    } else {
      await get().quickStartWithDrop([], rawStr, title);
    }
  },

  runAutopilot: async () => {
    const bundle = get().activeBundle;
    if (!bundle || get().autopilotBusy) return;
    set({
      autopilotBusy: true,
      autopilotError: null,
      autopilotSteps: DEFAULT_AUTOPILOT_STEPS.map((s) => ({ ...s, status: 'pending', summary: undefined })),
    });
    try {
      await api.streamAutopilot(bundle.project.id, {
        onStepStart: (ev) => {
          set((s) => ({
            autopilotSteps: s.autopilotSteps.map((st) =>
              st.step === ev.step ? { ...st, title: ev.title, status: 'running' } : st,
            ),
          }));
        },
        onStepDone: (ev) => {
          set((s) => ({
            autopilotSteps: s.autopilotSteps.map((st) =>
              st.step === ev.step ? { ...st, status: 'done', summary: ev.summary } : st,
            ),
          }));
        },
        onDone: (ev) => {
          set({
            activeBundle: ev.bundle,
            liveMessages: ev.bundle.chats || [],
            simulated: null,
            autopilotBusy: false,
            screen: 'workbench',
            activeTab: 'decision',
          });
          api.listProjects().then((res) => set({ projects: res.projects })).catch(() => {});
          api.getLlmConfig().then((st) => set({ llmStatus: st })).catch(() => {});
          get().showToast('全自动分析已完成！已为你生成可溯源商业洞察与策略方案', 'ok');
        },
        onError: (msg) => {
          set({ autopilotBusy: false, autopilotError: msg });
          get().showToast(msg, 'err');
        },
      });
    } catch (e: unknown) {
      const msg = (e as Error).message || '自动分析中断';
      set({ autopilotBusy: false, autopilotError: msg });
      get().showToast(msg, 'err');
    } finally {
      if (get().autopilotBusy) set({ autopilotBusy: false });
    }
  },

  refineSection: async (section, instruction) => {
    const bundle = get().activeBundle;
    if (!bundle) return false;
    if (bundle.project.is_template) {
      get().showToast('官方样板间为只读展示，请先点击顶部「复制为我的项目」再局部改写', 'info');
      return false;
    }
    try {
      const res = await api.refineStrategy(bundle.project.id, section, instruction);
      set({ activeBundle: res.bundle });
      api.getLlmConfig().then((st) => set({ llmStatus: st })).catch(() => {});
      get().showToast(res.summary || '已完成局部微调', 'ok');
      return true;
    } catch (e: unknown) {
      get().showToast((e as Error).message || '局部微调失败', 'err');
      return false;
    }
  },

  recomputeSentiment: async (patch) => {
    const bundle = get().activeBundle;
    if (!bundle) return;
    const isTpl = bundle.project.is_template;
    const baseCfg = get().simulated?.analysis_config || bundle.project.analysis_config;
    const merged = { ...baseCfg, ...patch, simulate: isTpl };
    const res = await api.recomputeAnalysis(bundle.project.id, merged);
    if (res.simulated) {
      set({ simulated: { analysis_config: res.analysis_config, metrics: res.metrics } });
    } else {
      await get().refreshActiveProject();
      set({ simulated: null });
    }
  },

  resetSimulation: () => set({ simulated: null }),

  openEvidence: async (code: string) => {
    const pid = get().activeBundle?.project.id;
    if (!pid || !code) return;
    set({ rightDrawer: 'evidence', evidenceLoading: true, evidenceError: null });
    try {
      const data = await api.resolveEvidence(pid, code);
      set({ evidenceData: data, evidenceLoading: false });
    } catch (e: unknown) {
      set({ evidenceError: (e as Error).message || '未找到对应证据', evidenceLoading: false });
    }
  },

  updateByok: async (cfg) => {
    saveByokConfig(cfg);
    set({ byok: cfg });
    const status = await api.getLlmConfig();
    set({ llmStatus: status });
  },

  sendChat: async (text: string) => {
    const bundle = get().activeBundle;
    if (!bundle || !text.trim() || get().chatBusy) return;
    const trimmed = text.trim();
    const userMsg: ChatMessage = {
      id: 'local-u-' + Date.now(),
      role: 'user',
      content: trimmed,
      tool_calls: [],
      created_at: new Date().toISOString(),
    };
    set((s) => ({
      chatBusy: true,
      liveMessages: [...s.liveMessages, userMsg],
      pendingToolCalls: [],
    }));

    let needRefresh = false;

    try {
      await api.streamChat(bundle.project.id, trimmed, {
        onToolStart: (ev) => {
          set((s) => ({
            pendingToolCalls: [
              ...s.pendingToolCalls,
              { name: ev.name, status: 'running', summary: ev.label || `正在调用 ${ev.name}…`, args: ev.args },
            ],
          }));
        },
        onToolResult: (ev) => {
          if (ev.canvas_refresh) needRefresh = true;
          if (ev.simulated_patch) set({ simulated: ev.simulated_patch });
          set((s) => ({
            pendingToolCalls: s.pendingToolCalls.map((t) =>
              t.name === ev.name && t.status === 'running'
                ? { ...t, status: ev.status === 'error' ? 'error' : 'done', summary: ev.summary }
                : t,
            ),
          }));
        },
        onCanvasRefresh: (ev) => {
          needRefresh = true;
          if (ev.simulated_patch) set({ simulated: ev.simulated_patch });
        },
        onDone: (ev) => {
          if (ev.simulated_patch) set({ simulated: ev.simulated_patch });
          const assistantMsg: ChatMessage = {
            id: 'local-a-' + Date.now(),
            role: 'assistant',
            content: ev.content,
            tool_calls: ev.tool_calls || get().pendingToolCalls,
            created_at: new Date().toISOString(),
          };
          set((s) => ({
            liveMessages: [...s.liveMessages, assistantMsg],
            pendingToolCalls: [],
          }));
        },
        onError: (msg) => {
          get().showToast(msg, 'err');
        },
      });

      if (needRefresh && !bundle.project.is_template) {
        await get().refreshActiveProject();
      }
      api.getLlmConfig().then((st) => set({ llmStatus: st })).catch(() => {});
    } catch (e: unknown) {
      get().showToast((e as Error).message || '发送失败', 'err');
    } finally {
      set({ chatBusy: false, pendingToolCalls: [] });
    }
  },
}));
