import React, { useMemo, useState } from 'react';
import { FileUp, Search, Trash2 } from 'lucide-react';
import { useWorkbenchStore } from '../../store/useWorkbenchStore';
import { EvidenceBadge } from '../EvidenceBadge';

export const EvidenceCanvas: React.FC = () => {
  const { activeBundle, setModal, deleteReportById } = useWorkbenchStore();
  const [filterType, setFilterType] = useState<string>('all');
  const [instFilter, setInstFilter] = useState<string>('all');
  const [query, setQuery] = useState('');

  if (!activeBundle) return null;
  const { project, reports, claims } = activeBundle;

  const filteredClaims = useMemo(() => {
    return claims.filter((c) => {
      if (filterType === 'errata' && !c.errata_corrected && !c.conflict_note) return false;
      if (filterType === 'dedup' && !c.dedup_group) return false;
      if (['fact', 'estimate', 'forecast'].includes(filterType) && c.claim_type !== filterType) return false;
      if (instFilter !== 'all' && c.institution !== instFilter) return false;
      if (query.trim()) {
        const q = query.trim().toLowerCase();
        if (!c.text.toLowerCase().includes(q) && !c.topic.toLowerCase().includes(q) && !c.evidence_code.toLowerCase().includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [claims, filterType, instFilter, query]);

  const errataClaims = claims.filter((c) => c.errata_corrected);
  const typeLabel: Record<string, string> = { fact: '客观事实', estimate: '机构测算/观点', forecast: '远期预测' };

  return (
    <div className="canvas-inner">
      <div className="page-head">
        <div>
          <div className="kicker">INDUSTRY REPORTS & PAGE-LEVEL EVIDENCE LEDGER</div>
          <h1 className="page-title">行业研报情报与页码溯源证据库</h1>
          <p className="page-desc">
            严格区分「客观事实 / 机构测算 / 远期预测」，自动归并同源转载与算术笔误，点击任意蓝色编号直接调取原始页全文。
          </p>
        </div>
        {!project.is_template && (
          <button type="button" className="btn btn-primary" onClick={() => setModal('omniIngest')}>
            <FileUp size={14} /> 补充行业研报 / 文档
          </button>
        )}
      </div>

      {/* Report Archive Cards */}
      <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))' }}>
        {reports.map((r) => (
          <div key={r.id} className="card" style={{ marginBottom: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
              <span className="mono" style={{ fontWeight: 700, color: 'var(--signal)' }}>{r.code} · {r.institution}</span>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span className="pill">{r.page_count} 页</span>
                {!project.is_template && (
                  <button
                    type="button"
                    className="icon-btn-subtle"
                    title="移除这份文档"
                    onClick={() => deleteReportById(r.id)}
                  >
                    <Trash2 size={12} />
                  </button>
                )}
              </div>
            </div>
            <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 6 }}>{r.title}</div>
            <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>{r.report_nature || r.extract_note}</div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 10, fontSize: 11, color: 'var(--ink-faint)' }}>
              <span>{r.publish_date || '日期未标注'}</span>
              <EvidenceBadge code={`${r.code}-P1`} />
            </div>
          </div>
        ))}
        {reports.length === 0 && (
          <div className="card" style={{ gridColumn: '1 / -1', textAlign: 'center', padding: 28, color: 'var(--ink-muted)' }}>
            当前为「纯用户原声洞察模式」，暂未导入行业研报文档。点击右上角随时可补充 PDF / Word / Markdown 研报。
          </div>
        )}
      </div>

      {/* Errata & Arithmetic Audit Spotlight */}
      {errataClaims.length > 0 && (
        <div className="card" style={{ marginTop: 16, borderLeft: '3.5px solid var(--risk)' }}>
          <div className="card-header">
            <h3 className="card-title" style={{ color: 'var(--risk)' }}>
              算术校验拦截 {errataClaims.length} 处研报原文笔误（已勘误防汇报误引）
            </h3>
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>证据编号</th>
                <th>机构与页码</th>
                <th>原文误写 → 核验修正</th>
              </tr>
            </thead>
            <tbody>
              {errataClaims.map((c) => (
                <tr key={c.id}>
                  <td><EvidenceBadge code={c.evidence_code} /></td>
                  <td style={{ whiteSpace: 'nowrap' }}>{c.institution} P{c.page_no}</td>
                  <td>
                    <span className="errata-strike">{c.errata_original}</span>
                    <span className="errata-fix">→ {c.errata_corrected}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Filterable Claims Ledger */}
      {claims.length > 0 && (
        <div className="card" style={{ marginTop: 16 }}>
          <div className="card-header" style={{ flexWrap: 'wrap', gap: 8 }}>
            <h3 className="card-title">逐条页码溯源论点台账（当前显示 {filteredClaims.length} / {claims.length} 条）</h3>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <select value={filterType} onChange={(e) => setFilterType(e.target.value)} style={{ height: 28, padding: '0 8px' }}>
                <option value="all">全部证据分级</option>
                <option value="fact">仅客观事实</option>
                <option value="estimate">仅机构测算/观点</option>
                <option value="forecast">仅远期预测</option>
                <option value="dedup">仅同源转载合并项</option>
                <option value="errata">仅冲突与笔误勘误</option>
              </select>
              <select value={instFilter} onChange={(e) => setInstFilter(e.target.value)} style={{ height: 28, padding: '0 8px' }}>
                <option value="all">全部机构</option>
                {reports.map((r) => (
                  <option key={r.id} value={r.institution}>{r.institution}</option>
                ))}
              </select>
              <div style={{ position: 'relative' }}>
                <Search size={13} style={{ position: 'absolute', left: 8, top: 8, color: 'var(--ink-faint)' }} />
                <input
                  type="text"
                  placeholder="搜关键词或页码…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  style={{ height: 28, padding: '0 8px 0 26px', border: '1px solid var(--line-strong)', borderRadius: 4 }}
                />
              </div>
            </div>
          </div>

          <div style={{ overflowX: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ minWidth: 120, whiteSpace: 'nowrap' }}>点击溯源</th>
                  <th style={{ minWidth: 132, whiteSpace: 'nowrap' }}>机构 / 页码</th>
                  <th style={{ minWidth: 108, whiteSpace: 'nowrap' }}>证据分级</th>
                  <th style={{ minWidth: 112, whiteSpace: 'nowrap' }}>主题</th>
                  <th>原文核心要点</th>
                  <th style={{ minWidth: 145, whiteSpace: 'nowrap' }}>口径 / 同源 / 勘误</th>
                </tr>
              </thead>
              <tbody>
                {filteredClaims.map((c) => (
                  <tr key={c.id}>
                    <td><EvidenceBadge code={c.evidence_code} /></td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <strong>{c.institution}</strong> <span className="mono">P{c.page_no}</span>
                    </td>
                    <td>
                      <span className={`pill pill-${c.claim_type}`}>{typeLabel[c.claim_type] || c.claim_type}</span>
                    </td>
                    <td style={{ whiteSpace: 'nowrap', color: 'var(--ink-muted)' }}>{c.topic}</td>
                    <td>{c.text}</td>
                    <td style={{ fontSize: 12 }}>
                      {c.errata_corrected && (
                        <div style={{ color: 'var(--risk)', fontWeight: 600 }}>勘误：{c.errata_corrected}</div>
                      )}
                      {c.dedup_group && (
                        <div className="pill" style={{ marginTop: 2 }}>
                          {c.is_primary ? '主证据' : '同源已去重'} · {c.dedup_group}
                        </div>
                      )}
                      {c.conflict_note && !c.errata_corrected && (
                        <div style={{ color: 'var(--risk)', marginTop: 2 }}>⚠ {c.conflict_note}</div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
