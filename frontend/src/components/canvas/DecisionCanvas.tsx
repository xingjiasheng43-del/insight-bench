import React, { useState } from 'react';
import {
  ArrowRight,
  Check,
  Copy,
  Loader2,
  MessageSquareText,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Wand2,
  X,
} from 'lucide-react';
import { useWorkbenchStore } from '../../store/useWorkbenchStore';
import type { RefineSection } from '../../types';
import { EvidenceBadge, EvidenceList } from '../EvidenceBadge';

const InlineRefineControl: React.FC<{
  section: RefineSection;
  placeholder: string;
  isTemplate: boolean;
}> = ({ section, placeholder, isTemplate }) => {
  const { refineSection, cloneActiveProject } = useWorkbenchStore();
  const [open, setOpen] = useState(false);
  const [instruction, setInstruction] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (!instruction.trim() || busy) return;
    setBusy(true);
    const ok = await refineSection(section, instruction.trim());
    setBusy(false);
    if (ok) {
      setInstruction('');
      setOpen(false);
    }
  };

  if (isTemplate) {
    return (
      <button
        type="button"
        className="btn btn-sm btn-ghost-signal"
        onClick={() => cloneActiveProject()}
        title="复制为我的项目后即可按需局部改写本模块"
      >
        <Wand2 size={12} /> 复制后可微调
      </button>
    );
  }

  if (!open) {
    return (
      <button type="button" className="btn btn-sm btn-ghost-signal" onClick={() => setOpen(true)}>
        <Wand2 size={12} /> 按需微调
      </button>
    );
  }

  return (
    <div className="inline-refine-box">
      <input
        type="text"
        value={instruction}
        onChange={(e) => setInstruction(e.target.value)}
        placeholder={placeholder}
        onKeyDown={(e) => {
          if (e.key === 'Enter') submit();
          if (e.key === 'Escape') setOpen(false);
        }}
        autoFocus
      />
      <button type="button" className="btn btn-sm btn-primary" disabled={busy || !instruction.trim()} onClick={submit}>
        {busy ? <Loader2 size={12} className="spin" /> : <Check size={12} />} {busy ? '改写中' : '应用'}
      </button>
      <button type="button" className="btn btn-sm" onClick={() => setOpen(false)} aria-label="取消">
        <X size={12} />
      </button>
    </div>
  );
};

export const DecisionCanvas: React.FC = () => {
  const {
    activeBundle,
    simulated,
    autopilotBusy,
    setActiveTab,
    openDrawer,
    cloneActiveProject,
    runAutopilot,
    setScreen,
  } = useWorkbenchStore();

  if (!activeBundle) return null;

  const { project, reports, claims, warnings } = activeBundle;
  const metrics = simulated?.metrics || project.metrics;
  const st = project.strategy || {};
  const diff = st.differentiated_strategy || {};
  const kpis = st.executive_kpis || [];
  const personas = st.personas || [];
  const swot = st.swot || {};
  const comps = st.competitors || [];
  const hasStrategy = Boolean(diff.headline);
  const topPainpoints =
    (metrics?.painpoints_brand_organic?.length ? metrics.painpoints_brand_organic : metrics?.painpoints_all) || [];
  const highWarnCount = warnings.filter((w) => w.severity === 'high').length;

  return (
    <div className="canvas-inner">
      {/* Gentle Showcase Hint Bar (never blocks clicks!) */}
      {project.is_template && (
        <div className="showcase-ribbon">
          <span>
            ★ <strong>官方完整商业样板间</strong>：你可以直接点击任意蓝色编号查看 PDF 原页与真实用户原话，或切到「② 用户原声」体验一键剥离水军控评。
          </span>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => cloneActiveProject()}>
            <Copy size={12} /> 复制为我的项目自由改写
          </button>
        </div>
      )}

      {/* Executive Page Header */}
      <div className="page-head">
        <div>
          <div className="kicker">
            EXECUTIVE DECISION BRIEF · {project.category} · 标的：{project.brand_name || project.name}
          </div>
          <h1 className="page-title">{project.name}</h1>
          <p className="page-desc">
            {project.description || '所有核心统计数字由实证引擎锁定，每一项洞察与策略均绑定真实页码或用户原话，点击蓝色编号即刻查验。'}
          </p>
        </div>
        {!project.is_template && (
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn" onClick={() => setScreen('wizard')}>
              管理资料池
            </button>
            <button type="button" className="btn btn-primary" disabled={autopilotBusy} onClick={runAutopilot}>
              <RefreshCw size={13} className={autopilotBusy ? 'spin' : ''} /> {hasStrategy ? '重跑全自动分析' : '一键生成商业策略'}
            </button>
          </div>
        )}
      </div>

      {/* Hero Core Differentiated Thesis */}
      {hasStrategy ? (
        <section className="hero-thesis-v2">
          <div className="hero-thesis-head">
            <span className="kicker" style={{ color: 'var(--signal)' }}>CORE STRATEGIC THESIS · 高管一页纸核心主张</span>
            <InlineRefineControl
              section="differentiated_strategy"
              placeholder="例如：聚焦双11小红书种草打法 / 强化价格带突围"
              isTemplate={project.is_template}
            />
          </div>
          <div className="hero-thesis-title">「{diff.headline}」</div>
          {diff.subheadline && <div className="hero-thesis-sub">{diff.subheadline}</div>}
          {diff.summary && <p className="hero-thesis-body">{diff.summary}</p>}

          {(diff.target_audience || diff.excluded_route) && (
            <div className="grid-2" style={{ gap: 10, marginTop: 14 }}>
              {diff.target_audience && (
                <div className="thesis-callout ok">
                  <strong>🎯 优先主攻人群：</strong>
                  {diff.target_audience}
                </div>
              )}
              {diff.excluded_route && (
                <div className="thesis-callout risk">
                  <strong>🚫 明确回避误区：</strong>
                  {diff.excluded_route}
                </div>
              )}
            </div>
          )}
        </section>
      ) : (
        <section className="empty-strategy-card">
          <Sparkles size={22} color="var(--signal)" />
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>资料已入库，尚未运行全自动洞察编排</div>
            <div style={{ fontSize: 13, color: 'var(--ink-muted)', marginTop: 3 }}>
              当前已有 {reports.length} 份研报与 {metrics?.n_total || 0} 条评论，点击右侧按钮一键完成痛点归纳、防幻觉体检与商业策略生成。
            </div>
          </div>
          <button type="button" className="btn btn-primary" disabled={autopilotBusy} onClick={runAutopilot}>
            <Sparkles size={14} /> 一键生成商业洞察
          </button>
        </section>
      )}

      {/* 4 Evidence-Backed KPI Cards */}
      {kpis.length > 0 && (
        <div className="kpi-grid">
          {kpis.map((k, idx) => (
            <div key={idx} className={`kpi-card tone-${k.tone || 'neutral'}`}>
              <div className="kpi-label">{k.label}</div>
              <div className="kpi-value tabular">{k.value}</div>
              <div style={{ fontSize: 12.5, color: 'var(--ink)' }}>{k.delta}</div>
              <div className="kpi-meta">
                <span className="mono" style={{ fontSize: 10.5 }}>{k.sample}</span>
                {k.evidence_id && <EvidenceBadge code={k.evidence_id} />}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Quick Cross-Navigation Strip: Voice Summary + Credibility Check */}
      <div className="grid-2" style={{ marginBottom: 20 }}>
        <div className="card compact-bridge-card" style={{ marginBottom: 0 }}>
          <div className="card-header" style={{ marginBottom: 8 }}>
            <h3 className="card-title">
              <MessageSquareText size={15} style={{ verticalAlign: '-2px', marginRight: 6, color: 'var(--signal)' }} />
              用户原声焦点速览
            </h3>
            <button type="button" className="btn btn-sm" onClick={() => setActiveTab('voice')}>
              深挖原声与去水军 <ArrowRight size={12} />
            </button>
          </div>
          <div style={{ fontSize: 13, color: 'var(--ink-muted)', lineHeight: 1.7 }}>
            共 <strong>{metrics?.n_total || 0}</strong> 条有效评论（品牌自然讨论 <strong>{metrics?.brand_organic?.n || 0}</strong> 条）。
            {topPainpoints.length > 0 ? (
              <>
                <br />
                最高频核心关注：
                <strong style={{ color: 'var(--ink)' }}>
                  {topPainpoints.slice(0, 3).map((p) => `${p.category}(${p.mentions})`).join(' ＞ ')}
                </strong>
              </>
            ) : (
              ' 补充评论后即可自动提炼真实痛点排行。'
            )}
          </div>
        </div>

        <div className="card compact-bridge-card" style={{ marginBottom: 0 }}>
          <div className="card-header" style={{ marginBottom: 8 }}>
            <h3 className="card-title">
              <ShieldCheck size={15} style={{ verticalAlign: '-2px', marginRight: 6, color: highWarnCount ? 'var(--risk)' : 'var(--ok)' }} />
              数据可信度与研报底座
            </h3>
            <button type="button" className="btn btn-sm" onClick={() => openDrawer('calibration')}>
              查看口径体检 ({warnings.length}) <ArrowRight size={12} />
            </button>
          </div>
          <div style={{ fontSize: 13, color: 'var(--ink-muted)', lineHeight: 1.7 }}>
            已索引 <strong>{reports.length}</strong> 份行业研报（<strong>{claims.length}</strong> 条可点击页码论点）。
            <br />
            防幻觉体检已标注 <strong style={{ color: highWarnCount ? 'var(--risk)' : 'var(--ok)' }}>{highWarnCount} 项重点风险边界</strong>，严防水军与远期预测误导决策。
          </div>
        </div>
      </div>

      {/* Section 1: Target Personas */}
      {personas.length > 0 && (
        <section className="strategy-block">
          <div className="strategy-block-head">
            <div>
              <div className="kicker">01 · TARGET PERSONAS</div>
              <h2 className="serif strategy-block-title">核心目标人群画像（按证据来源隔离）</h2>
            </div>
            <InlineRefineControl
              section="personas"
              placeholder="例如：补充一线城市 Z 世代学生党画像"
              isTemplate={project.is_template}
            />
          </div>
          <div className="persona-grid">
            {personas.map((p, idx) => (
              <div key={idx} className="persona-card">
                <div className={`persona-stripe ${p.source_group || 'brand_organic'}`} />
                <div className="persona-body" style={{ display: 'flex', flexDirection: 'column', flex: 1 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8, marginBottom: 4 }}>
                    <span className="mono" style={{ fontSize: 11, fontWeight: 700, color: 'var(--signal)', whiteSpace: 'nowrap', flexShrink: 0, paddingTop: 2 }}>
                      {p.code}
                    </span>
                    <span className="pill" style={{ fontSize: 10.5, lineHeight: 1.35 }}>{p.source_scope}</span>
                  </div>
                  <h3 className="serif" style={{ margin: '4px 0 8px', fontSize: 15.5 }}>{p.name}</h3>
                  <p style={{ fontSize: 12.5, color: 'var(--ink-muted)', margin: '0 0 8px' }}>{p.demographics}</p>
                  <div style={{ padding: '8px 10px', background: 'var(--paper-bg)', borderLeft: '2.5px solid var(--ink)', fontSize: 12.5, marginBottom: 10 }}>
                    <strong>核心诉求：</strong>{p.jtbd}
                  </div>
                  <div style={{ fontSize: 12.5, marginBottom: 10 }}>
                    <strong>下单阻力与痛点：</strong>
                    <ul style={{ margin: '4px 0 0', paddingLeft: 16 }}>
                      {(p.pain_points || []).map((pt, j) => <li key={j}>{pt}</li>)}
                    </ul>
                  </div>
                  <div style={{ marginTop: 'auto', paddingTop: 8, borderTop: '1px dashed var(--line)' }}>
                    <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginBottom: 4 }}>
                      <strong>触达触点：</strong>{(p.channels || []).join(' · ')}
                    </div>
                    <EvidenceList codes={p.evidence_ids} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Section 2: Commercial Action Plan (put high-value actions before SWOT for brand/ops teams!) */}
      {(diff.actions || []).length > 0 && (
        <section className="strategy-block">
          <div className="strategy-block-head">
            <div>
              <div className="kicker">02 · GO-TO-MARKET PLAYBOOK</div>
              <h2 className="serif strategy-block-title">可落地渠道营销动作与验收指标</h2>
            </div>
            <InlineRefineControl
              section="differentiated_strategy"
              placeholder="例如：增加抖音直播间破冰话术与转化动作"
              isTemplate={project.is_template}
            />
          </div>
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>渠道 / 阵地</th>
                  <th>核心可执行动作</th>
                  <th>量化验收指标 (KPI)</th>
                  <th>溯源证据</th>
                </tr>
              </thead>
              <tbody>
                {(diff.actions || []).map((a, idx) => (
                  <tr key={idx}>
                    <td style={{ fontWeight: 700, whiteSpace: 'nowrap' }}>{a.channel}</td>
                    <td>{a.action}</td>
                    <td style={{ color: 'var(--ok)', fontWeight: 500 }}>{a.kpi}</td>
                    <td><EvidenceList codes={a.evidence_ids} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Section 3: Competitor Benchmark */}
      {comps.length > 0 && (
        <section className="strategy-block">
          <div className="strategy-block-head">
            <div>
              <div className="kicker">03 · COMPETITIVE BENCHMARK</div>
              <h2 className="serif strategy-block-title">竞品格局对标与差异化壁垒</h2>
            </div>
            <InlineRefineControl
              section="competitors"
              placeholder="例如：新增竞品 X 的价格带与渠道对比"
              isTemplate={project.is_template}
            />
          </div>
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>品牌 / 路线</th>
                  <th>产品定位</th>
                  <th>关键参数与实证表现</th>
                  <th>结构性短板 / 差异壁垒</th>
                  <th>溯源证据</th>
                </tr>
              </thead>
              <tbody>
                {comps.map((c, idx) => (
                  <tr key={idx}>
                    <td style={{ fontWeight: 700, whiteSpace: 'nowrap' }}>{c.name}</td>
                    <td>{c.positioning}</td>
                    <td className="tabular">{c.specs}</td>
                    <td>{c.gap}</td>
                    <td><EvidenceList codes={c.evidence_ids} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Section 4: SWOT Matrix */}
      {(swot.S?.length || swot.W?.length || swot.O?.length || swot.T?.length) ? (
        <section className="strategy-block">
          <div className="strategy-block-head">
            <div>
              <div className="kicker">04 · EVIDENCE-BOUND SWOT MATRIX</div>
              <h2 className="serif strategy-block-title">SWOT 循证矩阵与交叉打法</h2>
            </div>
            <InlineRefineControl
              section="swot"
              placeholder="例如：补充供应链成本与渠道扩张威胁"
              isTemplate={project.is_template}
            />
          </div>
          <div className="swot-grid">
            {([
              ['S', 'S · 核心优势 Strengths', 'var(--ok)'],
              ['W', 'W · 关键短板 Weaknesses', 'var(--risk)'],
              ['O', 'O · 市场机会 Opportunities', 'var(--signal)'],
              ['T', 'T · 外部威胁 Threats', 'var(--sample-category)'],
            ] as const).map(([key, title, col]) => (
              <div key={key} className="swot-box" style={{ borderTop: `3px solid ${col}` }}>
                <h4 style={{ color: col }}>{title}</h4>
                {(swot[key] || []).map((item, i) => (
                  <div key={i} style={{ marginBottom: 10, paddingBottom: 8, borderBottom: '1px solid var(--line)' }}>
                    <div style={{ fontWeight: 700, fontSize: 13 }}>{item.title}</div>
                    <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginTop: 2 }}>{item.detail}</div>
                    <EvidenceList codes={item.evidence_ids} />
                  </div>
                ))}
              </div>
            ))}
          </div>

          {swot.cross_strategies && (
            <div className="card">
              <div className="card-header"><h3 className="card-title">SWOT 交叉战略打法</h3></div>
              <div className="grid-2" style={{ gap: 10 }}>
                {(['SO', 'ST', 'WO', 'WT'] as const).map((k) =>
                  swot.cross_strategies?.[k] ? (
                    <div key={k} style={{ padding: '10px 12px', background: 'var(--card-subtle)', border: '1px solid var(--line)', borderRadius: 4, fontSize: 12.5 }}>
                      <strong className="mono" style={{ color: 'var(--signal)', marginRight: 6 }}>{k}</strong>
                      {swot.cross_strategies[k]}
                    </div>
                  ) : null,
                )}
              </div>
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
};
