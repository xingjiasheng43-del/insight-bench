import React, { useEffect } from 'react';
import { RotateCcw } from 'lucide-react';
import { useWorkbenchStore } from './store/useWorkbenchStore';
import { ProjectHub } from './components/ProjectHub';
import { NewProjectWizard } from './components/NewProjectWizard';
import { TopBar } from './components/TopBar';
import { DecisionCanvas } from './components/canvas/DecisionCanvas';
import { VoiceLabCanvas } from './components/canvas/VoiceLabCanvas';
import { EvidenceCanvas } from './components/canvas/EvidenceCanvas';
import { EvidenceDrawer } from './components/EvidenceDrawer';
import { CalibrationDrawer } from './components/CalibrationDrawer';
import { CopilotDrawer } from './components/CopilotDrawer';
import { ExportDrawer } from './components/ExportDrawer';
import { Modals } from './components/Modals';

export const App: React.FC = () => {
  const {
    init,
    screen,
    loading,
    activeBundle,
    activeTab,
    rightDrawer,
    simulated,
    resetSimulation,
    cloneActiveProject,
    openDrawer,
    closeDrawer,
    setModal,
    handleExternalBookmarkletPayload,
    quickStartWithDrop,
    ingestAuto,
    toast,
  } = useWorkbenchStore();

  useEffect(() => {
    init();
  }, [init]);

  // Global keyboard shortcuts: Ctrl+K for AI Copilot, Esc to close drawers/modals
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        if (useWorkbenchStore.getState().screen === 'workbench') {
          e.preventDefault();
          const cur = useWorkbenchStore.getState().rightDrawer;
          if (cur === 'copilot') closeDrawer();
          else openDrawer('copilot');
        }
      } else if (e.key === 'Escape') {
        if (useWorkbenchStore.getState().modal) setModal(null);
        else if (useWorkbenchStore.getState().rightDrawer) closeDrawer();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [openDrawer, closeDrawer, setModal]);

  // Cross-window postMessage bridge for upgraded v2 Bookmarklet (bypasses site connect-src CSP!)
  useEffect(() => {
    const onMessage = (ev: MessageEvent) => {
      if (ev.data && ev.data.type === 'IB_COMMENT_PAYLOAD' && ev.data.payload) {
        try {
          (ev.source as WindowProxy | null)?.postMessage({ type: 'IB_BRIDGE_ACK' }, '*');
        } catch {
          // ignore cross-origin ack restrictions
        }
        handleExternalBookmarkletPayload(ev.data.payload);
      }
    };
    window.addEventListener('message', onMessage);
    if (window.opener && window.location.search.includes('bridge=1')) {
      try {
        window.opener.postMessage({ type: 'IB_BRIDGE_READY' }, '*');
      } catch {
        // ignore
      }
    }
    return () => window.removeEventListener('message', onMessage);
  }, [handleExternalBookmarkletPayload]);

  // Global Ctrl+V smart clipboard ingestion (when not typing inside an input/textarea)
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
        return;
      }
      const text = e.clipboardData?.getData('text/plain')?.trim();
      if (!text || text.length < 16) return;

      // Detect bookmarklet JSON packet or multi-line social comments
      const looksLikeBookmarklet = text.startsWith('{') && text.includes('"items"');
      const lines = text.split(/\r?\n/).filter((l) => l.trim().length >= 4);
      if (!looksLikeBookmarklet && lines.length < 3) return;

      e.preventDefault();
      if (looksLikeBookmarklet) {
        try {
          const parsed = JSON.parse(text);
          if (parsed && Array.isArray(parsed.items)) {
            handleExternalBookmarkletPayload(parsed);
            return;
          }
        } catch {
          // fall through
        }
      }
      const st = useWorkbenchStore.getState();
      if (st.activeBundle && !st.activeBundle.project.is_template && st.screen !== 'hub') {
        ingestAuto({ raw_text: text, source_name: '剪贴板一键粘贴评论' });
      } else {
        quickStartWithDrop([], text, '剪贴板一键导入洞察');
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [handleExternalBookmarkletPayload, ingestAuto, quickStartWithDrop]);

  return (
    <div className="app-shell">
      {screen === 'hub' && <ProjectHub />}

      {screen === 'wizard' && <NewProjectWizard />}

      {screen === 'workbench' && (
        <>
          <TopBar />

          {/* Ephemeral Simulation Banner on Showcase Template */}
          {simulated && (
            <div className="sim-banner">
              <span className="sim-banner-text">
                🔬 <strong>沙盒预览态</strong>：阈值 ±{simulated.analysis_config.threshold.toFixed(2)} · 疑问句还原
                {simulated.analysis_config.question_deweight ? '开' : '关'} · 控评剔除
                {simulated.analysis_config.exclude_promo ? '开' : '关'}（不影响官方样板间）
              </span>
              <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                <button type="button" className="btn btn-sm" onClick={resetSimulation}>
                  <RotateCcw size={12} /> 恢复默认
                </button>
                <button type="button" className="btn btn-sm btn-primary" onClick={() => cloneActiveProject()}>
                  复制保存为我的项目
                </button>
              </div>
            </div>
          )}

          <main className="workbench-main">
            {loading && !activeBundle ? (
              <div style={{ padding: 48, textAlign: 'center', color: 'var(--ink-muted)' }}>
                正在加载商业洞察工作台…
              </div>
            ) : (
              <>
                {activeTab === 'decision' && <DecisionCanvas />}
                {activeTab === 'voice' && <VoiceLabCanvas />}
                {activeTab === 'evidence' && <EvidenceCanvas />}
              </>
            )}
          </main>

          {/* Mutually Exclusive Right Slide-Over Drawers */}
          {rightDrawer === 'evidence' && <EvidenceDrawer />}
          {rightDrawer === 'calibration' && <CalibrationDrawer />}
          {rightDrawer === 'copilot' && <CopilotDrawer />}
          {rightDrawer === 'export' && <ExportDrawer />}
        </>
      )}

      <Modals />

      {toast && <div className={`toast ${toast.type}`}>{toast.text}</div>}
    </div>
  );
};

export default App;
