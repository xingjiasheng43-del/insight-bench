import React, { useState } from 'react';
import { CheckCircle2, RefreshCw, ShieldAlert, X } from 'lucide-react';
import { api } from '../api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { EvidenceList } from './EvidenceBadge';

export const CalibrationDrawer: React.FC = () => {
  const { activeBundle, rightDrawer, closeDrawer, refreshActiveProject, showToast } = useWorkbenchStore();
  const [running, setRunning] = useState(false);

  if (rightDrawer !== 'calibration' || !activeBundle) return null;

  const { project, warnings, reviewed_comments } = activeBundle;
  const unverified = project.strategy?.unverified_facts || [];
  const highCnt = warnings.filter((w) => w.severity === 'high').length;

  const rerun = async () => {
    setRunning(true);
    try {
      await api.calibrate(project.id);
      await refreshActiveProject();
      showToast('6 项防幻觉口径体检已重跑完成', 'ok');
    } catch (e: unknown) {
      showToast((e as Error).message, 'err');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={closeDrawer}>
      <div className="evidence-drawer wide-drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="防幻觉可信度体检抽屉">
        <div className="drawer-head">
          <div>
            <div className="kicker">CREDIBILITY & ANTI-HALLUCINATION GATE</div>
            <strong className="serif" style={{ fontSize: 16 }}>
              防幻觉口径体检（{warnings.length} 项提示{highCnt ? ` · ${highCnt} 项重点风险` : ''}）
            </strong>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn btn-sm btn-primary" disabled={running} onClick={rerun}>
              <RefreshCw size={12} className={running ? 'spin' : ''} /> 重新体检
            </button>
            <button type="button" className="btn btn-sm" onClick={closeDrawer}>
              <X size={14} /> 关闭
            </button>
          </div>
        </div>

        <div className="drawer-body">
          <p style={{ marginTop: 0, fontSize: 12.5, color: 'var(--ink-muted)' }}>
            通过 6 条确定性规则自动审查样本规模、水军控评稀释、品类风险误归因、同源转载与远期预测分歧，帮你在汇报前拦住数据翻车风险。
          </p>

          {warnings.length === 0 ? (
            <div className="card" style={{ color: 'var(--ok)', display: 'flex', alignItems: 'center', gap: 8 }}>
              <CheckCircle2 size={16} /> 当前数据口径健康，未检出高危风险提示。
            </div>
          ) : (
            warnings.map((w) => {
              const isHigh = w.severity === 'high';
              return (
                <div
                  key={w.id}
                  style={{
                    padding: '12px 14px',
                    marginBottom: 10,
                    borderRadius: 6,
                    background: isHigh ? 'var(--risk-soft)' : 'var(--card-bg)',
                    border: `1px solid ${isHigh ? 'rgba(174,58,40,0.28)' : 'var(--line)'}`,
                    borderLeft: `4px solid ${isHigh ? 'var(--risk)' : 'var(--sample-category)'}`,
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <strong style={{ color: isHigh ? 'var(--risk)' : 'var(--ink)', fontSize: 13.5, display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      {isHigh && <ShieldAlert size={14} />} {w.title}
                    </strong>
                    <span className="mono" style={{ fontSize: 10, color: 'var(--ink-faint)' }}>{w.rule_code}</span>
                  </div>
                  <p style={{ margin: '6px 0 4px', fontSize: 12.5, color: 'var(--ink)' }}>{w.detail}</p>
                  <EvidenceList codes={w.evidence_refs} />
                </div>
              );
            })
          )}

          {/* Pending Facts */}
          <div className="card" style={{ marginTop: 14 }}>
            <div className="kicker" style={{ marginBottom: 6 }}>策略落地前待业务核实清单（{unverified.length}）</div>
            {unverified.length === 0 ? (
              <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>暂无待核实事项。</div>
            ) : (
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.8 }}>
                {unverified.map((u, idx) => <li key={idx}>{u}</li>)}
              </ul>
            )}
          </div>

          {/* Human Review Log */}
          <div className="card" style={{ marginTop: 12 }}>
            <div className="kicker" style={{ marginBottom: 6 }}>高赞/争议评论人工复核记录（{reviewed_comments.length} 条）</div>
            {reviewed_comments.length === 0 ? (
              <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                暂无人工复核改判记录。在「② 用户原声与痛点」点击任意评论即可进行人工校正。
              </div>
            ) : (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>编号 / 作者</th>
                    <th>赞</th>
                    <th>改判结论</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  {reviewed_comments.slice(0, 10).map((rc) => (
                    <tr key={rc.id}>
                      <td>
                        <EvidenceList codes={[rc.evidence_code]} />
                        <div style={{ fontSize: 11 }}>{rc.author}</div>
                      </td>
                      <td className="mono tabular">{rc.likes}</td>
                      <td>
                        <span className={`pill pill-${rc.final_label === '正' ? 'pos' : rc.final_label === '负' ? 'neg' : 'neu'}`}>
                          {rc.final_label}
                        </span>
                      </td>
                      <td style={{ fontSize: 12 }}>{rc.human_note || rc.method}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
