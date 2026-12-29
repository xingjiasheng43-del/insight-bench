import React, { useEffect, useMemo, useState } from 'react';
import type * as echarts from 'echarts';
import {
  ChevronDown,
  ChevronUp,
  HelpCircle,
  MessageSquarePlus,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from 'lucide-react';
import { api } from '../../api';
import { useWorkbenchStore } from '../../store/useWorkbenchStore';
import type { CommentItem } from '../../types';
import { EChartBox } from '../EChartBox';
import { EvidenceBadge } from '../EvidenceBadge';

const GROUP_CN: Record<string, string> = {
  brand_organic: '品牌自然讨论',
  promo_suspect: '疑似控评/水军',
  category_ref: '品类/竞品参照',
};

const STRICTNESS_PRESETS = [
  { id: 'loose', label: '宽松探索', threshold: 0.10, desc: '捕捉更多弱情绪信号' },
  { id: 'standard', label: '标准实证', threshold: 0.15, desc: '默认推荐均衡口径' },
  { id: 'strict', label: '严格口碑', threshold: 0.22, desc: '仅高置信表达计入正负' },
];

export const VoiceLabCanvas: React.FC = () => {
  const {
    activeBundle,
    simulated,
    recomputeSentiment,
    resetSimulation,
    openEvidence,
    refreshActiveProject,
    setModal,
    showToast,
  } = useWorkbenchStore();

  const [recomputing, setRecomputing] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [totalComments, setTotalComments] = useState(0);
  const [groupFilter, setGroupFilter] = useState('all');
  const [labelFilter, setLabelFilter] = useState('all');
  const [topicFilter, setTopicFilter] = useState('all');
  const [sortBy, setSortBy] = useState('likes');
  const [search, setSearch] = useState('');
  const [newWord, setNewWord] = useState('');
  const [newWordPolar, setNewWordPolar] = useState<'pos' | 'neg'>('neg');

  const projectId = activeBundle?.project.id;
  const isTemplate = !!activeBundle?.project.is_template;
  const cfg = simulated?.analysis_config || activeBundle?.project.analysis_config;
  const metrics = simulated?.metrics || activeBundle?.project.metrics;

  const loadComments = async () => {
    if (!projectId) return;
    try {
      const res = await api.listComments(projectId, {
        sample_group: groupFilter,
        label: labelFilter,
        topic: topicFilter,
        search,
        sort: sortBy,
        limit: 40,
      });
      setComments(res.items);
      setTotalComments(res.total);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadComments();
  }, [projectId, groupFilter, labelFilter, topicFilter, sortBy, search, activeBundle?.project.updated_at, simulated]);

  if (!activeBundle || !cfg || !metrics) return null;

  const triggerRecompute = async (patch: Record<string, unknown>) => {
    setRecomputing(true);
    try {
      await recomputeSentiment(patch);
    } catch (e: unknown) {
      showToast((e as Error).message, 'err');
    } finally {
      setRecomputing(false);
    }
  };

  const handleAddLexiconWord = async () => {
    const w = newWord.trim();
    if (!w) return;
    if (newWordPolar === 'pos') {
      await triggerRecompute({ pos_lexicon: { ...cfg.pos_lexicon, [w]: 0.45 } });
    } else {
      await triggerRecompute({ neg_lexicon: { ...cfg.neg_lexicon, [w]: -0.5 } });
    }
    setNewWord('');
    showToast(`已将「${w}」加入${newWordPolar === 'pos' ? '正向' : '负向'}词典并即时重算`, 'ok');
  };

  const handleSourceGroupChange = async (sourceId: string, newGroup: string) => {
    if (isTemplate) {
      showToast('当前为官方样板间，请点击顶部「复制为我的项目」再调整数据源分组', 'info');
      return;
    }
    await api.updateSourceGroup(activeBundle.project.id, sourceId, newGroup);
    await refreshActiveProject();
    showToast('已更新样本分组并刷新全量指标', 'ok');
  };

  // Compute live water-army contrast for instant "aha!" visual feedback
  const promoStat = metrics.promo_suspect;
  const organicStat = metrics.brand_organic;
  const hasPromo = (promoStat?.n || 0) > 0;
  const promoDeltaPt = hasPromo && organicStat?.n ? Number((promoStat.pos_pct - organicStat.pos_pct).toFixed(1)) : 0;

  const currentPresetId =
    Math.abs(cfg.threshold - 0.10) < 0.015
      ? 'loose'
      : Math.abs(cfg.threshold - 0.22) < 0.02
        ? 'strict'
        : Math.abs(cfg.threshold - 0.15) < 0.015
          ? 'standard'
          : 'custom';

  // Chart 1: Three-layer sample sentiment stacked bar
  const groupChartOpt: echarts.EChartsOption = useMemo(() => {
    const groups = metrics.by_sample_group || [];
    const hideTiny = (p: { value?: unknown }) => (Number(p.value) >= 5 ? `${p.value}%` : '');
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0, right: 0, textStyle: { fontSize: 11.5, color: '#5A5B52' } },
      grid: { left: 122, right: 24, top: 34, bottom: 26 },
      xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%', fontSize: 11, color: '#5A5B52' } },
      yAxis: {
        type: 'category',
        inverse: true,
        data: groups.map((g) => `${g.name}\n(n=${g.n})`),
        axisLabel: { fontSize: 11.5, color: '#14150F' },
      },
      series: [
        { name: '正面', type: 'bar', stack: 's', barWidth: 24, itemStyle: { color: '#17604A', borderRadius: [2, 0, 0, 2] }, label: { show: true, formatter: hideTiny, fontSize: 10.5, color: '#fff' }, data: groups.map((g) => g.pos_pct) },
        { name: '中性/观望', type: 'bar', stack: 's', barWidth: 24, itemStyle: { color: '#D2D0C5' }, label: { show: true, formatter: hideTiny, fontSize: 10.5, color: '#14150F' }, data: groups.map((g) => g.neu_pct) },
        { name: '负面吐槽', type: 'bar', stack: 's', barWidth: 24, itemStyle: { color: '#AE3A28', borderRadius: [0, 2, 2, 0] }, label: { show: true, formatter: hideTiny, fontSize: 10.5, color: '#fff' }, data: groups.map((g) => g.neg_pct) },
      ],
    };
  }, [metrics]);

  // Chart 2: Pain points All vs Brand Organic
  const painChartOpt: echarts.EChartsOption = useMemo(() => {
    const top = (metrics.painpoints_all || []).slice(0, 9);
    const orgMap = new Map((metrics.painpoints_brand_organic || []).map((x) => [x.category, x.mentions]));
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { top: 0, right: 0, textStyle: { fontSize: 11.5, color: '#5A5B52' } },
      grid: { left: 114, right: 36, top: 34, bottom: 24 },
      xAxis: { type: 'value', axisLabel: { fontSize: 10.5, color: '#5A5B52' } },
      yAxis: { type: 'category', inverse: true, data: top.map((t) => t.category), axisLabel: { fontSize: 11.5, color: '#14150F' } },
      series: [
        { name: '全样本提及', type: 'bar', barGap: '-100%', barWidth: 18, itemStyle: { color: '#DCE1F0', borderRadius: 2 }, data: top.map((t) => t.mentions) },
        { name: '品牌自然讨论', type: 'bar', barWidth: 18, itemStyle: { color: '#1B3FC4', borderRadius: 2 }, label: { show: true, position: 'right', fontSize: 10.5, color: '#1B3FC4' }, data: top.map((t) => orgMap.get(t.category) || 0) },
      ],
    };
  }, [metrics]);

  // Chart 3 (Inside Advanced White-box Drawer): Score distribution histogram
  const histChartOpt: echarts.EChartsOption = useMemo(() => {
    const hist = metrics.score_histogram || [];
    const tau = metrics.threshold ?? 0.15;
    return {
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 16, top: 18, bottom: 28 },
      xAxis: {
        type: 'category',
        data: hist.map((h, i) => (i === hist.length - 1 ? '1.0' : `${h.bin_start.toFixed(1)}`)),
        axisLabel: { fontSize: 10, color: '#5A5B52', interval: 0, formatter: (val: string, idx: number) => (idx % 2 === 0 || idx === hist.length - 1 ? val : '') },
      },
      yAxis: { type: 'value', axisLabel: { fontSize: 10, color: '#5A5B52' } },
      series: [
        {
          name: '评论数',
          type: 'bar',
          data: hist.map((h) => {
            const mid = (h.bin_start + h.bin_end) / 2;
            const color = mid <= -tau ? '#AE3A28' : mid >= tau ? '#17604A' : '#B8B6AC';
            return { value: h.count, itemStyle: { color } };
          }),
        },
      ],
    };
  }, [metrics]);

  const allTopicNames = Object.keys(cfg.topic_lexicon || {});

  if (metrics.n_total === 0) {
    return (
      <div className="canvas-inner">
        <div className="empty-strategy-card" style={{ marginTop: 24 }}>
          <MessageSquarePlus size={24} color="var(--signal)" />
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>当前项目暂未导入用户评论原声</div>
            <div style={{ fontSize: 13, color: 'var(--ink-muted)', marginTop: 3 }}>
              拖入小红书/微博/电商评论 Excel、CSV 或直接按 Ctrl+V 粘贴评论，系统将自动识别控评水军并提炼真实痛点。
            </div>
          </div>
          {!isTemplate && (
            <button type="button" className="btn btn-primary" onClick={() => setModal('omniIngest')}>
              + 导入社媒评论
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="canvas-inner">
      <div className="page-head">
        <div>
          <div className="kicker">VOICE OF CUSTOMER & PAIN-POINT LAB</div>
          <h1 className="page-title">用户原声、真实口碑与核心痛点拆解</h1>
          <p className="page-desc">
            一键切换商业口径开关，立即查看剔除疑似水军、还原购前疑问后的真实口碑走势；点击任意评论可查验打分依据或人工改判。
          </p>
        </div>
        {!isTemplate && (
          <button type="button" className="btn btn-primary" onClick={() => setModal('omniIngest')}>
            <MessageSquarePlus size={14} /> 补充社媒评论
          </button>
        )}
      </div>

      {/* Business-First 3-Switch Calibration Bar (No scary math exposed by default!) */}
      <div className="voice-switch-bar">
        <div className="voice-switches-row">
          <button
            type="button"
            className={`biz-toggle ${cfg.exclude_promo ? 'active-risk' : ''}`}
            disabled={recomputing}
            onClick={() => triggerRecompute({ exclude_promo: !cfg.exclude_promo })}
          >
            <ShieldAlert size={15} />
            <div>
              <div className="biz-toggle-title">
                {cfg.exclude_promo ? '已剔除疑似水军/控评' : '一键剔除水军/控评'}
              </div>
              <div className="biz-toggle-sub">
                {hasPromo ? `识别到 ${promoStat.n} 条高短句疑似控评` : '当前未检测到明显控评源'}
              </div>
            </div>
          </button>

          <button
            type="button"
            className={`biz-toggle ${cfg.question_deweight ? 'active-ok' : ''}`}
            disabled={recomputing}
            onClick={() => triggerRecompute({ question_deweight: !cfg.question_deweight })}
          >
            <HelpCircle size={15} />
            <div>
              <div className="biz-toggle-title">
                {cfg.question_deweight ? '已还原购前疑问句' : '还原购前疑问句'}
              </div>
              <div className="biz-toggle-sub">
                避免将「多少钱/会不会踩雷」误算差评（生效 {metrics.question_adjusted_count} 条）
              </div>
            </div>
          </button>

          <div className="strictness-group">
            <span className="strictness-label">判定严格度</span>
            <div className="strictness-pills">
              {STRICTNESS_PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className={`strict-pill ${currentPresetId === p.id ? 'active' : ''}`}
                  title={`${p.desc}（阈值 ±${p.threshold.toFixed(2)}）`}
                  disabled={recomputing}
                  onClick={() => triggerRecompute({ threshold: p.threshold })}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            className="btn btn-sm"
            style={{ marginLeft: 'auto' }}
            onClick={() => setAdvancedOpen((v) => !v)}
          >
            <SlidersHorizontal size={13} /> 高级白盒调参 {advancedOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
          </button>
        </div>

        {/* Instant Live Metric Summary Strip */}
        <div className="voice-summary-strip">
          <div>
            当前统计样本 <strong className="mono tabular">{metrics.n_active}</strong> 条（全量 {metrics.n_total} 条）：
            <span className="stat-dot pos">正面 {metrics.overall.pos_pct}%</span>
            <span className="stat-dot neu">中性/观望 {metrics.overall.neu_pct}%</span>
            <span className="stat-dot neg">负面吐槽 {metrics.overall.neg_pct}%</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {hasPromo && promoDeltaPt >= 15 && (
              <span className="promo-contrast-badge">
                ⚠ 控评组好评率比真实自然讨论虚高 +{promoDeltaPt}pt
              </span>
            )}
            {simulated && (
              <button type="button" className="btn btn-sm" onClick={resetSimulation}>
                <RotateCcw size={12} /> 恢复默认口径
              </button>
            )}
            {recomputing && <RefreshCw size={13} className="spin" color="var(--signal)" />}
          </div>
        </div>
      </div>

      {/* Collapsible Advanced White-Box Engineering Drawer */}
      {advancedOpen && (
        <div className="advanced-whitebox-panel">
          <div className="advanced-grid">
            <div className="card" style={{ marginBottom: 0 }}>
              <div className="kicker" style={{ marginBottom: 8 }}>FINE-GRAINED WHITE-BOX PARAMETERS</div>
              <div style={{ marginBottom: 14 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, fontWeight: 600, marginBottom: 6 }}>
                  <span>正负情感得分阈值 (±τ)</span>
                  <span className="mono" style={{ color: 'var(--signal)' }}>±{Number(cfg.threshold).toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0.05}
                  max={0.40}
                  step={0.01}
                  value={cfg.threshold}
                  onChange={(e) => triggerRecompute({ threshold: parseFloat(e.target.value) })}
                  style={{ width: '100%', accentColor: 'var(--signal)' }}
                />
                <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 4 }}>
                  得分落在 [-0.2, +0.2] 区间占比：{metrics.within_02_pct}%｜人工复核覆盖：{metrics.human_reviewed_count} 条
                </div>
              </div>

              <div>
                <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 6 }}>实时增补领域正/负情感词典</div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <select value={newWordPolar} onChange={(e) => setNewWordPolar(e.target.value as 'pos' | 'neg')} style={{ height: 30, padding: '0 8px' }}>
                    <option value="neg">负向吐槽词</option>
                    <option value="pos">正向种草词</option>
                  </select>
                  <input
                    type="text"
                    placeholder="如：压鼻梁 / 搓泥 / 真香"
                    value={newWord}
                    onChange={(e) => setNewWord(e.target.value)}
                    style={{ flex: 1, height: 30, padding: '0 8px', border: '1px solid var(--line-strong)', borderRadius: 4 }}
                  />
                  <button type="button" className="btn btn-sm btn-primary" onClick={handleAddLexiconWord}>重算</button>
                </div>
              </div>
            </div>

            <div className="card" style={{ marginBottom: 0 }}>
              <div className="card-header" style={{ marginBottom: 6 }}>
                <h3 className="card-title" style={{ fontSize: 13.5 }}>情感得分连续分布直方图（[-1, +1]）</h3>
                <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>阈值 ±{Number(cfg.threshold).toFixed(2)}</span>
              </div>
              <EChartBox option={histChartOpt} height={175} />
            </div>
          </div>

          {/* Comment Sources & Manual Stratification Override */}
          <div className="card" style={{ marginTop: 12, marginBottom: 0 }}>
            <div className="card-header" style={{ marginBottom: 8 }}>
              <h3 className="card-title" style={{ fontSize: 13.5 }}>评论来源档案与样本分层微调</h3>
              <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>支持随时纠正自动分层结果</span>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>来源名称</th>
                  <th>平台</th>
                  <th>有效数</th>
                  <th>短句率</th>
                  <th>所属分层</th>
                </tr>
              </thead>
              <tbody>
                {activeBundle.comment_sources.map((s) => (
                  <tr key={s.id}>
                    <td style={{ fontWeight: 600 }}>
                      {s.name} {s.promo_warning ? <span style={{ color: 'var(--risk)', fontSize: 11 }}>⚠ 控评提醒</span> : null}
                    </td>
                    <td>{s.platform}</td>
                    <td className="mono tabular">{s.valid_count}</td>
                    <td className="mono tabular" style={{ color: s.short_reply_pct >= 75 ? 'var(--risk)' : 'inherit' }}>
                      {s.short_reply_pct}%
                    </td>
                    <td>
                      <select
                        value={s.sample_group}
                        disabled={isTemplate}
                        onChange={(e) => handleSourceGroupChange(s.id, e.target.value)}
                        style={{ height: 26, fontSize: 12 }}
                      >
                        <option value="brand_organic">品牌自然讨论</option>
                        <option value="promo_suspect">疑似控评/水军</option>
                        <option value="category_ref">品类/竞品参照</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 2 Clean Primary Charts */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">三层样本情感结构拆解（拒绝混算虚高好评）</h3>
            <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>悬停查看精确占比</span>
          </div>
          <EChartBox option={groupChartOpt} height={240} />
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">用户高频痛点与关注焦点 Top 排行</h3>
            <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>全样本 vs 品牌自然讨论</span>
          </div>
          <EChartBox option={painChartOpt} height={240} />
        </div>
      </div>

      {/* Original Voice Explorer */}
      <div className="card">
        <div className="card-header" style={{ flexWrap: 'wrap', gap: 8 }}>
          <h3 className="card-title">原始用户评论溯源流（匹配 {totalComments} 条 · 点击任意行查看打分轨迹或人工改判）</h3>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <select value={groupFilter} onChange={(e) => setGroupFilter(e.target.value)} style={{ height: 28 }}>
              <option value="all">全部样本层</option>
              <option value="brand_organic">仅品牌自然讨论</option>
              <option value="promo_suspect">仅疑似控评/水军</option>
              <option value="category_ref">仅品类/竞品参照</option>
            </select>
            <select value={labelFilter} onChange={(e) => setLabelFilter(e.target.value)} style={{ height: 28 }}>
              <option value="all">全部情绪</option>
              <option value="负">仅负面吐槽</option>
              <option value="中">仅中性/观望</option>
              <option value="正">仅正面评价</option>
            </select>
            <select value={topicFilter} onChange={(e) => setTopicFilter(e.target.value)} style={{ height: 28 }}>
              <option value="all">全部痛点议题</option>
              {allTopicNames.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
            <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} style={{ height: 28 }}>
              <option value="likes">按高赞排序</option>
              <option value="score_asc">按最负面排序</option>
              <option value="score_desc">按最正面排序</option>
              <option value="uncertain">按争议/临界排序</option>
            </select>
            <div style={{ position: 'relative' }}>
              <Search size={13} style={{ position: 'absolute', left: 8, top: 8, color: 'var(--ink-faint)' }} />
              <input
                type="text"
                placeholder="搜关键词或原话…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ height: 28, width: 150, padding: '0 8px 0 26px', border: '1px solid var(--line-strong)', borderRadius: 4 }}
              />
            </div>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>溯源编号</th>
                <th>来源与分层</th>
                <th>点赞</th>
                <th>用户原话</th>
                <th>情绪判定</th>
                <th>命中议题</th>
              </tr>
            </thead>
            <tbody>
              {comments.map((c) => (
                <tr key={c.id} className="clickable-row" onClick={() => openEvidence(c.evidence_code)}>
                  <td onClick={(e) => e.stopPropagation()}>
                    <EvidenceBadge code={c.evidence_code} />
                  </td>
                  <td style={{ whiteSpace: 'nowrap', fontSize: 12 }}>
                    <div style={{ fontWeight: 600 }}>{c.author}</div>
                    <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                      {c.platform} · {GROUP_CN[c.sample_group] || c.sample_group}
                    </div>
                  </td>
                  <td className="mono tabular" style={{ fontWeight: c.likes >= 50 ? 700 : 400 }}>{c.likes}</td>
                  <td style={{ maxWidth: 460 }}>
                    {c.text}
                    {c.question_adjusted && <span className="pill" style={{ marginLeft: 6, fontSize: 10 }}>购前疑问修正</span>}
                    {c.human_label && <span className="pill pill-fact" style={{ marginLeft: 6, fontSize: 10 }}>人工复核</span>}
                  </td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    <span className={`pill pill-${c.final_label === '正' ? 'pos' : c.final_label === '负' ? 'neg' : 'neu'}`}>
                      {c.final_label} ({c.final_score >= 0 ? '+' : ''}{Number(c.final_score).toFixed(2)})
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                      {(c.topics || []).map((t) => (
                        <span key={t} className="pill" style={{ fontSize: 10.5 }}>{t}</span>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
              {comments.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', color: 'var(--ink-muted)', padding: 24 }}>
                    没有匹配当前筛选条件的评论原声
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
