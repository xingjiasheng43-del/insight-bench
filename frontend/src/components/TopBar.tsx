import React from 'react';
import {
  ArrowLeft,
  Copy,
  Download,
  FilePlus2,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import type { CanvasTab } from '../types';

export const TopBar: React.FC = () => {
  const {
    activeBundle,
    activeTab,
    rightDrawer,
    llmStatus,
    simulated,
    goHub,
    setActiveTab,
    openDrawer,
    closeDrawer,
    setModal,
    cloneActiveProject,
  } = useWorkbenchStore();

  const cur = activeBundle?.project;
  const warnings = activeBundle?.warnings || [];
  const highCount = warnings.filter((w) => w.severity === 'high').length;
  const metrics = simulated?.metrics || cur?.metrics;
  const tier = llmStatus?.active.tier || 'offline';

  const tabs: { id: CanvasTab; label: string; count?: number }[] = [
    { id: 'decision', label: '决策与策略' },
    { id: 'voice', label: '用户原声', count: metrics?.n_total ?? 0 },
    { id: 'evidence', label: '研报证据库', count: activeBundle?.claims.length ?? 0 },
  ];

  const toggleDrawer = (kind: 'calibration' | 'copilot' | 'export') => {
    if (rightDrawer === kind) closeDrawer();
    else openDrawer(kind);
  };

  return (
    <header className="topbar workbench-topbar">
      {/* Left: Back to Hub + Project Name */}
      <div className="topbar-left" style={{ minWidth: 0, flexShrink: 1 }}>
        <button type="button" className="btn btn-sm" onClick={goHub} title="返回项目大厅">
          <ArrowLeft size={14} /> 大厅
        </button>

        <div className="topbar-project-meta">
          <span className="topbar-project-name" title={cur?.name}>
            {cur?.name || '加载中…'}
          </span>
          {cur?.is_template && <span className="showcase-mini-pill">样板间</span>}
        </div>

        {cur?.is_template ? (
          <button
            type="button"
            className="btn btn-sm btn-soft-signal"
            onClick={() => cloneActiveProject()}
            title="复制一份到你的专属沙盒，自由导入新资料与改写策略"
          >
            <Copy size={13} /> 复制项目
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => setModal('omniIngest')}
            title="继续投递研报文档或社媒评论"
          >
            <FilePlus2 size={13} /> 补充资料
          </button>
        )}
      </div>

      {/* Center: Clean 3-View Segmented Switcher */}
      <nav className="segmented-nav" aria-label="商业洞察核心视图">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`seg-btn ${activeTab === t.id ? 'active' : ''}`}
            onClick={() => setActiveTab(t.id)}
          >
            <span>{t.label}</span>
            {t.count !== undefined && <span className="seg-count tabular">{t.count}</span>}
          </button>
        ))}
      </nav>

      {/* Right: Credibility Badge + AI Copilot Drawer + Export Drawer */}
      <div className="topbar-right">
        <button
          type="button"
          className={`credibility-pill ${highCount > 0 ? 'tone-alert' : warnings.length > 0 ? 'tone-warn' : 'tone-ok'} ${rightDrawer === 'calibration' ? 'active' : ''}`}
          onClick={() => toggleDrawer('calibration')}
          title="查看 6 项防幻觉口径体检详情与研报勘误"
        >
          {highCount > 0 ? <ShieldAlert size={13} /> : <ShieldCheck size={13} />}
          <span>
            {highCount > 0
              ? `体检 · ${highCount}项关注`
              : warnings.length > 0
                ? `体检 · ${warnings.length}项提醒`
                : '体检通过'}
          </span>
        </button>

        <button
          type="button"
          className={`btn btn-sm ${rightDrawer === 'copilot' ? 'btn-primary' : ''}`}
          onClick={() => toggleDrawer('copilot')}
          title="呼出 AI 研究副驾驶进行自由追问与指令分析 (Ctrl+K)"
        >
          <Sparkles size={13} /> AI 副驾驶
        </button>

        <button
          type="button"
          className="icon-btn-bordered"
          onClick={() => setModal('llmSettings')}
          title={`模型配置（当前：${tier === 'hosted' ? '云端托管 AI' : tier === 'byok' ? '自带 Key' : '本地实证引擎'}）`}
        >
          <span className={`tier-dot ${tier}`} />
          <Settings2 size={14} />
        </button>

        <button
          type="button"
          className="btn btn-primary btn-sm"
          onClick={() => toggleDrawer('export')}
        >
          <Download size={13} /> 导出报告
        </button>
      </div>
    </header>
  );
};
