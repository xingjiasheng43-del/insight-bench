import React, { useRef, useState } from 'react';
import {
  ArrowRight,
  Bookmark,
  Clock,
  FileUp,
  FolderPlus,
  Layers,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  UploadCloud,
  Zap,
} from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export const ProjectHub: React.FC = () => {
  const {
    projects,
    demoPacks,
    llmStatus,
    loading,
    openProject,
    setModal,
    quickStartWithDrop,
    startDemoPack,
    deleteProjectById,
  } = useWorkbenchStore();

  const [dragOver, setDragOver] = useState(false);
  const [startingDemoId, setStartingDemoId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const templates = projects.filter((p) => p.is_template);
  const personalProjects = projects.filter((p) => !p.is_template);
  const tier = llmStatus?.active.tier || 'offline';
  const retentionDays = llmStatus?.retention_days || 7;

  const tierLabel =
    tier === 'byok'
      ? `自带 Key · ${llmStatus?.active.model}`
      : tier === 'hosted'
        ? `云端 AI 已就绪 (${llmStatus?.active.quota_used}/${llmStatus?.active.quota_limit})`
        : '本地实证引擎';

  const handleDropFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    await quickStartWithDrop(Array.from(fileList));
  };

  const handleDemoLaunch = async (demoId: string) => {
    setStartingDemoId(demoId);
    try {
      await startDemoPack(demoId, true);
    } finally {
      setStartingDemoId(null);
    }
  };

  return (
    <div className="hub-shell">
      {/* Minimal Hub Header */}
      <header className="topbar">
        <div className="topbar-left">
          <div className="brand-mark" style={{ borderRight: 'none' }}>
            <div className="optical-reticle" aria-hidden="true" />
            <div>
              <div className="brand-title">循证洞察台</div>
              <span className="brand-sub">INSIGHTBENCH · 商业用户洞察工作台</span>
            </div>
          </div>
        </div>

        <div className="topbar-right">
          <button type="button" className="btn" onClick={() => setModal('bookmarklet')}>
            <Bookmark size={14} /> 免安装一键抓评
          </button>
          <button type="button" className="tier-pill" onClick={() => setModal('llmSettings')} title={llmStatus?.active.note}>
            <span className={`tier-dot ${tier}`} />
            <span>{tierLabel}</span>
            <Settings2 size={13} style={{ opacity: 0.65 }} />
          </button>
        </div>
      </header>

      <main className="hub-scroll">
        <div className="hub-container">
          {/* Hero Omni-Dropzone */}
          <section
            className={`hub-hero ${dragOver ? 'drag-over' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              handleDropFiles(e.dataTransfer.files);
            }}
          >
            <div className="hub-hero-copy">
              <div className="kicker" style={{ color: 'var(--signal)' }}>
                EVIDENCE-FIRST COMMERCIAL INSIGHT ENGINE
              </div>
              <h1 className="hub-headline serif">
                把研报和评论区丢进来，<br />
                3 分钟产出可溯源的商业洞察与策略
              </h1>
              <p className="hub-subline">
                自动为 PDF/Word 建立页码锚点，自动识别并隔离水军控评，6 项防幻觉口径体检保底，每一条洞察点开即看原始出处。
              </p>

              <div className="hub-hero-actions">
                <button
                  type="button"
                  className="btn btn-primary btn-lg"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <FileUp size={16} /> 拖入或选择资料立即分析
                </button>
                <button
                  type="button"
                  className="btn btn-lg"
                  onClick={() => setModal('newProject')}
                >
                  <FolderPlus size={16} /> 新建洞察项目
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.docx,.md,.txt,.csv,.xlsx,.xls,.json"
                  style={{ display: 'none' }}
                  onChange={(e) => handleDropFiles(e.target.files)}
                />
              </div>

              <div className="hub-hero-hints">
                <span><ShieldCheck size={13} /> 自动区分品牌自然讨论 / 疑似水军 / 竞品参照</span>
                <span><Zap size={13} /> 任意页面按 <kbd>Ctrl+V</kbd> 直接粘贴评论或小书签包</span>
              </div>
            </div>

            <div
              className="hub-drop-card"
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click();
              }}
            >
              <div className="hub-drop-icon">
                <UploadCloud size={28} />
              </div>
              <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 4 }}>
                {dragOver ? '松开鼠标，自动创建项目并智能识别' : '万能资料投递区'}
              </div>
              <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', lineHeight: 1.6 }}>
                支持混合拖入 <strong>PDF / Word 研报</strong> 与 <strong>Excel / CSV / 文本评论</strong>
                <br />
                兼容新红、千瓜、蝉妈妈、电商评价导出表
              </div>
              <div className="hub-format-pills">
                <span>PDF</span>
                <span>DOCX</span>
                <span>XLSX / CSV</span>
                <span>JSON / TXT</span>
              </div>
            </div>
          </section>

          {/* 30-Second Zero-Prep Demo Packs */}
          {demoPacks.length > 0 && (
            <section className="hub-section">
              <div className="hub-section-head">
                <div>
                  <div className="kicker">TRY IN 30 SECONDS · 零素材极速体验</div>
                  <h2 className="hub-section-title serif">手头没资料？点一个商业示例包，亲历全自动出稿</h2>
                </div>
                <span className="hub-note-pill">
                  <Sparkles size={12} /> 1 键载入真实多层次素材并运行全流程
                </span>
              </div>

              <div className="demo-grid">
                {demoPacks.map((pack) => {
                  const busy = startingDemoId === pack.id;
                  return (
                    <div key={pack.id} className="demo-card">
                      <div className="demo-card-top">
                        <span className="pill pill-fact">{pack.category}</span>
                        <span className="demo-badge">{pack.badge}</span>
                      </div>
                      <h3 className="serif demo-card-title">{pack.name}</h3>
                      <p className="demo-card-desc">{pack.tagline}</p>
                      <ul className="demo-highlights">
                        {pack.highlights.map((h, i) => (
                          <li key={i}>{h}</li>
                        ))}
                      </ul>
                      <div className="demo-card-foot">
                        <span className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                          {pack.report_pages} 页简报 × {pack.comment_count} 条分层评论
                        </span>
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={busy || loading}
                          onClick={() => handleDemoLaunch(pack.id)}
                        >
                          <Zap size={14} /> {busy ? '正在运行自动分析…' : '立即体验全流程'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* My Projects & Official Showcase */}
          <section className="hub-section">
            <div className="hub-section-head">
              <div>
                <div className="kicker">WORKSPACE & BENCHMARK SHOWCASE</div>
                <h2 className="hub-section-title serif">我的分析空间与官方标杆全案</h2>
              </div>
              <span className="hub-note-pill" title="公网体验环境按浏览器会话隔离保存">
                <Clock size={12} /> 体验空间数据独立隔离保存 {retentionDays} 天，建议随时导出 Word
              </span>
            </div>

            <div className="project-grid">
              {/* Official Showcase Template(s) */}
              {templates.map((p) => (
                <div key={p.id} className="project-card showcase" onClick={() => openProject(p.id, 'workbench')}>
                  <div className="project-card-top">
                    <span className="showcase-tag">★ 官方标杆全案</span>
                    <span className="pill">{p.category}</span>
                  </div>
                  <h3 className="serif project-card-title">{p.name}</h3>
                  <p className="project-card-desc">
                    {p.description || '内置 6 份券商/智库 PDF 原页索引 × 753 条三层社媒评论与完整循证策略，点开即可交互体验水军剥离与原文溯源。'}
                  </p>
                  <div className="project-card-meta">
                    <span className="mono">
                      <Layers size={12} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                      {p.metrics?.n_total || 753} 条评论 · 完整可溯源
                    </span>
                    <span className="project-enter-link">
                      进入体验 <ArrowRight size={13} />
                    </span>
                  </div>
                </div>
              ))}

              {/* Personal Projects */}
              {personalProjects.map((p) => {
                const hasStrategy = Boolean(p.strategy?.differentiated_strategy?.headline);
                return (
                  <div key={p.id} className="project-card" onClick={() => openProject(p.id)}>
                    <div className="project-card-top">
                      <span className={`pill ${hasStrategy ? 'pill-pos' : 'pill-estimate'}`}>
                        {hasStrategy ? '已完成洞察' : '待投递/分析'}
                      </span>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span className="pill">{p.category}</span>
                        <button
                          type="button"
                          className="icon-btn-subtle"
                          title="删除项目"
                          onClick={(e) => {
                            e.stopPropagation();
                            if (confirm(`确认删除项目「${p.name}」吗？`)) deleteProjectById(p.id);
                          }}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                    <h3 className="serif project-card-title">{p.name}</h3>
                    <p className="project-card-desc">
                      {p.strategy?.differentiated_strategy?.headline
                        ? `核心主张：「${p.strategy.differentiated_strategy.headline}」`
                        : p.description || `分析标的：${p.brand_name || p.name}`}
                    </p>
                    <div className="project-card-meta">
                      <span className="mono">{p.metrics?.n_total || 0} 条评论 · {p.updated_at?.slice(0, 10)}</span>
                      <span className="project-enter-link">
                        {hasStrategy ? '继续查看' : '继续向导'} <ArrowRight size={13} />
                      </span>
                    </div>
                  </div>
                );
              })}

              {/* Quick Create Card */}
              <button type="button" className="project-card create-card" onClick={() => setModal('newProject')}>
                <FolderPlus size={24} style={{ color: 'var(--signal)' }} />
                <div style={{ fontWeight: 700, fontSize: 14, marginTop: 6 }}>新建商业洞察项目</div>
                <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
                  支持任意消费品类，自动定制痛点词库
                </div>
              </button>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
};
