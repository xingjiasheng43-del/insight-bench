import React, { useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bookmark,
  CheckCircle2,
  ClipboardPaste,
  FileText,
  Loader2,
  MessageSquareText,
  Rocket,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { api } from '../api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

const GROUP_OPTIONS: { value: 'brand_organic' | 'promo_suspect' | 'category_ref'; label: string }[] = [
  { value: 'brand_organic', label: '🔵 品牌自然讨论' },
  { value: 'promo_suspect', label: '🟣 疑似控评/水军' },
  { value: 'category_ref', label: '🟡 品类/竞品参照' },
];

export const NewProjectWizard: React.FC = () => {
  const {
    activeBundle,
    ingestBusy,
    lastIngestLog,
    autopilotBusy,
    autopilotSteps,
    autopilotError,
    goHub,
    setScreen,
    setModal,
    ingestAuto,
    deleteReportById,
    deleteCommentSourceById,
    refreshActiveProject,
    runAutopilot,
    showToast,
  } = useWorkbenchStore();

  const [dragOver, setDragOver] = useState(false);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteText, setPasteText] = useState('');
  const [pasteSourceName, setPasteSourceName] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  if (!activeBundle) return null;
  const { project, reports, comment_sources } = activeBundle;
  const totalComments = project.metrics?.n_total || 0;
  const hasAnyData = reports.length > 0 || comment_sources.length > 0;
  const stepIndex = autopilotBusy ? 2 : 1;

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    await ingestAuto({ files: Array.from(fileList) });
  };

  const handlePasteSubmit = async () => {
    if (!pasteText.trim()) return;
    const res = await ingestAuto({
      raw_text: pasteText,
      source_name: pasteSourceName.trim() || '粘贴社媒/资料内容',
    });
    if (res.some((r) => r.kind !== 'error')) {
      setPasteText('');
      setPasteSourceName('');
      setPasteOpen(false);
    }
  };

  const handleGroupChange = async (sourceId: string, group: string) => {
    try {
      await api.updateSourceGroup(project.id, sourceId, group);
      await refreshActiveProject();
      showToast('已更新该评论源的分层归属并即时重算', 'ok');
    } catch (e: unknown) {
      showToast((e as Error).message, 'err');
    }
  };

  return (
    <div className="wizard-shell">
      <header className="topbar">
        <div className="topbar-left">
          <button type="button" className="btn" onClick={goHub}>
            <ArrowLeft size={14} /> 返回大厅
          </button>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <strong className="serif" style={{ fontSize: 15 }}>{project.name}</strong>
            <span className="pill">{project.category}</span>
          </div>
        </div>

        <div className="wizard-stepper" aria-label="极速洞察步骤">
          <span className={`step-chip ${stepIndex === 1 ? 'active' : 'done'}`}>
            <strong>1</strong> 投递资料（自动分层）
          </span>
          <span className="step-sep">→</span>
          <span className={`step-chip ${stepIndex === 2 ? 'active' : ''}`}>
            <strong>2</strong> 一键全自动分析
          </span>
          <span className="step-sep">→</span>
          <span className="step-chip">
            <strong>3</strong> 查看商业洞察
          </span>
        </div>

        <div className="topbar-right">
          {hasAnyData && !autopilotBusy && (
            <button type="button" className="btn" onClick={() => setScreen('workbench')}>
              直接进入工作台 <ArrowRight size={13} />
            </button>
          )}
        </div>
      </header>

      <main className="wizard-scroll">
        <div className="wizard-container">
          {autopilotBusy ? (
            /* Step 2: Live Autopilot SSE Stage */
            <div className="autopilot-stage">
              <div className="autopilot-head">
                <div className="autopilot-spinner">
                  <Sparkles size={24} className="pulse-icon" />
                </div>
                <div>
                  <div className="kicker" style={{ color: 'var(--signal)' }}>AUTOPILOT EVIDENCE PIPELINE</div>
                  <h1 className="serif" style={{ margin: '2px 0 4px', fontSize: 22 }}>
                    正在为你全自动编排「{project.brand_name || project.name}」商业洞察…
                  </h1>
                  <p style={{ margin: 0, fontSize: 13, color: 'var(--ink-muted)' }}>
                    所有数字由 Python 实证引擎锁定，AI 只做标签归纳与证据绑定策略，绝不编造数据。
                  </p>
                </div>
              </div>

              <div className="autopilot-steps">
                {autopilotSteps.map((st) => (
                  <div key={st.step} className={`autopilot-step-row status-${st.status}`}>
                    <div className="autopilot-step-icon">
                      {st.status === 'done' ? (
                        <CheckCircle2 size={18} color="var(--ok)" />
                      ) : st.status === 'running' ? (
                        <Loader2 size={18} className="spin" color="var(--signal)" />
                      ) : (
                        <span className="step-num-dot">{st.step}</span>
                      )}
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontWeight: 700, fontSize: 14 }}>{st.title}</div>
                      <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginTop: 2 }}>
                        {st.summary || (st.status === 'running' ? '正在执行引擎计算与校验…' : '等待前序步骤完成')}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            /* Step 1: Zero-Config Omni-Dropzone & Asset Staging */
            <>
              <div style={{ marginBottom: 18 }}>
                <div className="kicker" style={{ color: 'var(--signal)' }}>STEP 1 · OMNI-DROPZONE · 零配置资料投递</div>
                <h1 className="serif" style={{ margin: '4px 0 6px', fontSize: 24 }}>
                  把研报与评论一次性丢进来，剩下的交给我们自动分类
                </h1>
                <p style={{ margin: 0, fontSize: 13.5, color: 'var(--ink-muted)' }}>
                  无需提前区分“自然讨论 / 水军控评 / 品类参照”——系统会自动识别文件类型、检测高短句控评并完成分层；仅传研报或仅传评论也能完整运行。
                </p>
              </div>

              {autopilotError && (
                <div className="alert-inline-err">
                  <AlertTriangle size={15} /> {autopilotError}
                </div>
              )}

              {/* Unified Dropzone */}
              <div
                className={`omni-dropzone ${dragOver ? 'drag-over' : ''}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  handleFiles(e.dataTransfer.files);
                }}
              >
                <input
                  ref={fileRef}
                  type="file"
                  multiple
                  accept=".pdf,.docx,.md,.txt,.csv,.xlsx,.xls,.json"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    handleFiles(e.target.files);
                    e.target.value = '';
                  }}
                />
                <div className="omni-drop-icon">
                  {ingestBusy ? <Loader2 size={26} className="spin" /> : <UploadCloud size={26} />}
                </div>
                <div style={{ fontWeight: 700, fontSize: 15.5, marginBottom: 4 }}>
                  {ingestBusy ? '正在智能解析文档页码与评论分层…' : '拖拽任意资料到此处，或点击选择多个文件'}
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginBottom: 14 }}>
                  行业研报（PDF / Word / MD） · 评论表格（Excel / CSV / JSON） · 直接按 <kbd>Ctrl+V</kbd> 粘贴剪贴板内容
                </div>
                <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-primary" disabled={ingestBusy} onClick={() => fileRef.current?.click()}>
                    选择本地文件（可多选）
                  </button>
                  <button type="button" className="btn" onClick={() => setPasteOpen((v) => !v)}>
                    <ClipboardPaste size={14} /> {pasteOpen ? '收起文本粘贴框' : '直接粘贴评论 / 网页文本'}
                  </button>
                  <button type="button" className="btn" onClick={() => setModal('bookmarklet')}>
                    <Bookmark size={14} /> 浏览器一键抓评小书签
                  </button>
                </div>
              </div>

              {/* Optional Paste Box */}
              {pasteOpen && (
                <div className="card" style={{ marginTop: 14 }}>
                  <div className="field" style={{ marginBottom: 10 }}>
                    <label>资料名称（可选，系统可自动识别小书签标题）</label>
                    <input
                      type="text"
                      placeholder="例如：小红书品牌热评 / 竞品对比笔记"
                      value={pasteSourceName}
                      onChange={(e) => setPasteSourceName(e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ marginBottom: 10 }}>
                    <label>粘贴评论区原文、小书签 JSON 或行业简报文本</label>
                    <textarea
                      style={{ minHeight: 110 }}
                      placeholder={'用户A：口感很清爽，就是23块一杯稍微有点贵\n用户B：请问这款会不会喝完晚上失眠呀？\n（也支持直接粘贴小书签复制的 JSON）'}
                      value={pasteText}
                      onChange={(e) => setPasteText(e.target.value)}
                    />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                    <button type="button" className="btn" onClick={() => setPasteOpen(false)}>取消</button>
                    <button type="button" className="btn btn-primary" disabled={ingestBusy || !pasteText.trim()} onClick={handlePasteSubmit}>
                      {ingestBusy ? '智能识别中…' : '自动识别并加入资料池'}
                    </button>
                  </div>
                </div>
              )}

              {/* Auto-classification Explainability Toast Feed */}
              {lastIngestLog.length > 0 && (
                <div className="ingest-log-strip">
                  <div className="kicker" style={{ marginBottom: 6 }}>最近自动识别记录</div>
                  {lastIngestLog.slice(0, 4).map((item, idx) => (
                    <div key={idx} className={`ingest-log-row ${item.kind}`}>
                      <strong>{item.name}</strong>
                      <span>{item.reason}</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Staged Assets List */}
              <div className="card" style={{ marginTop: 16 }}>
                <div className="card-header">
                  <h3 className="card-title">
                    已就绪资料池（{reports.length} 份研报文档 · {comment_sources.length} 批共 {totalComments} 条评论）
                  </h3>
                  <span style={{ fontSize: 12, color: 'var(--ink-muted)' }}>系统已自动分层，如有需要可随时微调</span>
                </div>

                {!hasAnyData ? (
                  <div style={{ padding: '20px 0', textAlign: 'center', color: 'var(--ink-muted)', fontSize: 13 }}>
                    资料池暂为空。拖入至少 1 份研报或 1 批社媒评论后，即可开启一键全自动分析。
                  </div>
                ) : (
                  <div className="asset-list">
                    {reports.map((r) => (
                      <div key={r.id} className="asset-row">
                        <div className="asset-icon report"><FileText size={16} /></div>
                        <div className="asset-main">
                          <div style={{ fontWeight: 600 }}>{r.title || r.filename}</div>
                          <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                            {r.code} · {r.institution} · 共 {r.page_count} 页原文锚点 · {r.extract_note}
                          </div>
                        </div>
                        <span className="pill pill-fact">行业文档</span>
                        <button
                          type="button"
                          className="icon-btn-subtle"
                          title="移除此研报"
                          onClick={() => deleteReportById(r.id)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}

                    {comment_sources.map((s) => (
                      <div key={s.id} className="asset-row">
                        <div className={`asset-icon comment ${s.sample_group}`}>
                          <MessageSquareText size={16} />
                        </div>
                        <div className="asset-main">
                          <div style={{ fontWeight: 600 }}>{s.name}</div>
                          <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                            {s.platform} · 有效 {s.valid_count} 条 · 短句率 {s.short_reply_pct}%
                            {s.promo_warning ? (
                              <span style={{ color: 'var(--risk)', fontWeight: 600, marginLeft: 6 }}>
                                ⚠ 已触发疑似控评特征
                              </span>
                            ) : null}
                          </div>
                        </div>
                        <select
                          className="group-inline-select"
                          value={s.sample_group}
                          onChange={(e) => handleGroupChange(s.id, e.target.value)}
                          aria-label="调整样本分组"
                        >
                          {GROUP_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value}>{o.label}</option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="icon-btn-subtle"
                          title="移除此评论源"
                          onClick={() => deleteCommentSourceById(s.id)}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Sticky Primary CTA */}
              <div className="wizard-footer-cta">
                <div style={{ fontSize: 13, color: 'var(--ink-muted)' }}>
                  {hasAnyData
                    ? '资料已就绪：点击右侧按钮将自动归纳品类痛点、完成 6 项防幻觉体检并生成商业策略。'
                    : '提示：至少投入 1 份文档或 1 批评论即可开始分析。'}
                </div>
                <button
                  type="button"
                  className="btn btn-primary btn-lg"
                  disabled={!hasAnyData || ingestBusy}
                  onClick={runAutopilot}
                >
                  <Rocket size={16} /> 一键生成商业洞察与策略
                </button>
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  );
};
