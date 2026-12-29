import React, { useState } from 'react';
import { BookOpen, Check, MessageSquareQuote, X } from 'lucide-react';
import { api } from '../api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

const GROUP_CN: Record<string, string> = {
  brand_organic: '品牌自然讨论',
  promo_suspect: '投放/控评样本',
  category_ref: '品类参照样本',
};

/** Merge broken hard line-wraps from PDF text extraction into clean readable paragraphs. */
function reflowPdfText(raw: string): string {
  const lines = raw.replace(/\r/g, '').split('\n');
  const out: string[] = [];
  for (const line of lines) {
    const t = line.trim();
    if (!t) {
      if (out.length && out[out.length - 1] !== '') out.push('');
      continue;
    }
    const isHeading = /^(?:[一二三四五六七八九十]+[、.]|\d+(?:\.\d+)*\s|图表|资料来源|数据来源|注[:：]|■|●|◆)/.test(t);
    if (out.length === 0 || out[out.length - 1] === '' || isHeading) {
      out.push(t);
    } else {
      const prev = out[out.length - 1];
      if (/[。！？；：.!?:]$/.test(prev)) {
        out.push(t);
      } else {
        const needsSpace = /[A-Za-z0-9]$/.test(prev) && /^[A-Za-z0-9]/.test(t);
        out[out.length - 1] = prev + (needsSpace ? ' ' : '') + t;
      }
    }
  }
  return out.join('\n');
}

export const EvidenceDrawer: React.FC = () => {
  const {
    activeBundle,
    rightDrawer,
    evidenceLoading,
    evidenceData,
    evidenceError,
    closeDrawer,
    refreshActiveProject,
    openEvidence,
    showToast,
  } = useWorkbenchStore();

  const [reviewNote, setReviewNote] = useState('');
  const [saving, setSaving] = useState(false);

  if (rightDrawer !== 'evidence') return null;

  const isTemplate = !!activeBundle?.project.is_template;

  const submitHumanReview = async (commentId: string, code: string, label: '正' | '中' | '负' | null) => {
    if (!activeBundle) return;
    if (isTemplate) {
      showToast('当前为官方样板间，请先点击顶部「复制为我的项目」后再提交人工复核', 'info');
      return;
    }
    setSaving(true);
    try {
      await api.reviewComment(activeBundle.project.id, commentId, label, reviewNote || `在证据抽屉中人工改判为「${label || '恢复算法判定'}」`);
      await refreshActiveProject();
      await openEvidence(code);
      setReviewNote('');
      showToast('已记录人工复核并实时重算全量统计指标', 'ok');
    } catch (e: unknown) {
      showToast((e as Error).message, 'err');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={closeDrawer}>
      <div className="evidence-drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="证据溯源抽屉">
        <div className="drawer-head">
          <div>
            <div className="kicker">EVIDENCE INSPECTOR · 原始证据溯源</div>
            <div className="mono" style={{ fontSize: 15, fontWeight: 700, color: 'var(--signal)' }}>
              {evidenceData?.evidence_code || '正在定位证据…'}
            </div>
          </div>
          <button type="button" className="btn btn-sm" onClick={closeDrawer}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div className="drawer-body">
          {evidenceLoading && <div style={{ color: 'var(--ink-muted)' }}>正在调取原始页码文本 / 评论轨迹…</div>}
          {evidenceError && <div style={{ color: 'var(--risk)' }}>{evidenceError}</div>}

          {!evidenceLoading && evidenceData && (evidenceData.kind === 'report_claim' || evidenceData.kind === 'report_page') && (
            <div>
              <div className="card">
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                  <BookOpen size={15} color="var(--signal)" />
                  <strong>{evidenceData.report?.institution || evidenceData.claim?.institution}</strong>
                  <span className="pill pill-estimate">第 {evidenceData.claim?.page_no ?? evidenceData.page_no} 页</span>
                  {evidenceData.claim && (
                    <span className={`pill pill-${evidenceData.claim.claim_type}`}>
                      {evidenceData.claim.claim_type === 'fact' ? '报告事实' : evidenceData.claim.claim_type === 'forecast' ? '远期预测' : '机构测算/观点'}
                    </span>
                  )}
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginBottom: 10 }}>
                  {evidenceData.report?.title}（{evidenceData.report?.filename}）
                </div>

                {evidenceData.claim && (
                  <div style={{ padding: '10px 12px', background: 'var(--paper-bg)', borderLeft: '3px solid var(--signal)', fontSize: 13.5 }}>
                    {evidenceData.claim.text}
                  </div>
                )}

                {evidenceData.claim?.errata_corrected && (
                  <div style={{ marginTop: 10, padding: '8px 10px', background: 'var(--risk-soft)', fontSize: 12.5 }}>
                    <div style={{ fontWeight: 700, color: 'var(--risk)', marginBottom: 3 }}>主控算术勘误记录</div>
                    <span className="errata-strike">{evidenceData.claim.errata_original}</span>
                    <span className="errata-fix">→ {evidenceData.claim.errata_corrected}</span>
                  </div>
                )}

                {evidenceData.claim?.conflict_note && (
                  <div style={{ marginTop: 8, fontSize: 12, color: 'var(--risk)' }}>
                    ⚠ 口径备注：{evidenceData.claim.conflict_note}
                  </div>
                )}
              </div>

              <div className="kicker" style={{ margin: '14px 0 6px' }}>
                PDF 第 {evidenceData.claim?.page_no ?? evidenceData.page_no} 页原文全文摘录
              </div>
              <div className="page-excerpt">
                {evidenceData.page_text ? reflowPdfText(evidenceData.page_text) : '该页为图表/图片页或暂无可提取正文。'}
              </div>
            </div>
          )}

          {!evidenceLoading && evidenceData && evidenceData.kind === 'comment' && evidenceData.comment && (
            <div>
              <div className="card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <MessageSquareQuote size={15} color="var(--signal)" />
                    <strong>{evidenceData.comment.author || '匿名用户'}</strong>
                    <span className="pill">{evidenceData.comment.platform} · {evidenceData.comment.level}</span>
                  </div>
                  <span className="mono" style={{ fontWeight: 700 }}>👍 {evidenceData.comment.likes}</span>
                </div>

                <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginBottom: 10 }}>
                  <span className={`sample-dot ${evidenceData.comment.sample_group}`} />
                  {GROUP_CN[evidenceData.comment.sample_group] || evidenceData.comment.sample_group}
                  {evidenceData.comment.source_name ? ` ｜ 来源：${evidenceData.comment.source_name}` : ''}
                  {evidenceData.comment.date ? ` ｜ ${evidenceData.comment.date}` : ''}
                </div>

                <blockquote
                  style={{
                    margin: 0,
                    padding: '12px 14px',
                    background: 'var(--paper-bg)',
                    borderLeft: '3px solid var(--ink)',
                    fontSize: 14,
                    lineHeight: 1.7,
                  }}
                >
                  “{evidenceData.comment.text}”
                </blockquote>

                <div style={{ marginTop: 12, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  <span className={`pill pill-${evidenceData.comment.final_label === '正' ? 'pos' : evidenceData.comment.final_label === '负' ? 'neg' : 'neu'}`}>
                    最终判定：{evidenceData.comment.final_label}（{evidenceData.comment.final_score}）
                  </span>
                  {evidenceData.comment.question_adjusted && (
                    <span className="pill pill-estimate">已触发疑问句降权防误判</span>
                  )}
                  {(evidenceData.comment.topics || []).map((t) => (
                    <span key={t} className="pill">#{t}</span>
                  ))}
                </div>
              </div>

              <div className="card">
                <div className="kicker" style={{ marginBottom: 8 }}>PYTHON 白盒打分轨迹</div>
                <table className="data-table">
                  <tbody>
                    <tr>
                      <td style={{ color: 'var(--ink-muted)' }}>SnowNLP 原始分</td>
                      <td className="mono tabular">{evidenceData.comment.snownlp_score} → 基础映射 {evidenceData.comment.base_score}</td>
                    </tr>
                    <tr>
                      <td style={{ color: 'var(--ink-muted)' }}>命中领域词典</td>
                      <td className="mono">{evidenceData.comment.lex_hits || '（无命中）'}</td>
                    </tr>
                    <tr>
                      <td style={{ color: 'var(--ink-muted)' }}>判定链路</td>
                      <td className="mono">{evidenceData.comment.method}</td>
                    </tr>
                    {evidenceData.comment.human_label && (
                      <tr>
                        <td style={{ color: 'var(--ok)', fontWeight: 600 }}>人工复核覆盖</td>
                        <td>
                          <strong>{evidenceData.comment.human_label}</strong>（{evidenceData.comment.human_note || '已复核'}）
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <div className="card">
                <div className="kicker" style={{ marginBottom: 8 }}>人工复核纠偏（Human-in-the-Loop）</div>
                <div className="field">
                  <input
                    type="text"
                    placeholder="填写复核理由（如：属于购前参数询问而非负面差评）"
                    value={reviewNote}
                    onChange={(e) => setReviewNote(e.target.value)}
                  />
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {(['正', '中', '负'] as const).map((lbl) => (
                    <button
                      key={lbl}
                      type="button"
                      className="btn btn-sm"
                      disabled={saving}
                      onClick={() => submitHumanReview(evidenceData.comment!.id, evidenceData.evidence_code, lbl)}
                    >
                      <Check size={12} /> 改判为「{lbl}」
                    </button>
                  ))}
                  {evidenceData.comment.human_label && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={saving}
                      onClick={() => submitHumanReview(evidenceData.comment!.id, evidenceData.evidence_code, null)}
                    >
                      恢复算法原判
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
