import React, { useEffect, useState } from 'react';
import { Download, FileText, X } from 'lucide-react';
import { api } from '../api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export const ExportDrawer: React.FC = () => {
  const { activeBundle, rightDrawer, closeDrawer, showToast } = useWorkbenchStore();
  const [includeAudit, setIncludeAudit] = useState(true);
  const [markdown, setMarkdown] = useState('');
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState<null | 'docx' | 'md'>(null);

  const pid = activeBundle?.project.id;

  useEffect(() => {
    if (rightDrawer !== 'export' || !pid) return;
    setLoading(true);
    api
      .getReportPreview(pid, includeAudit)
      .then((res) => setMarkdown(res.markdown))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [rightDrawer, pid, includeAudit, activeBundle?.project.updated_at]);

  if (rightDrawer !== 'export' || !activeBundle) return null;

  const handleDownload = async (fmt: 'docx' | 'md') => {
    setDownloading(fmt);
    try {
      await api.downloadExport(activeBundle.project.id, fmt, includeAudit);
      showToast(
        `已生成并开始下载 ${fmt === 'docx' ? '商业洞察 Word 报告（含 300DPI 高清图表）' : 'Markdown 完整报告'}`,
        'ok',
      );
    } catch (e: unknown) {
      showToast((e as Error).message, 'err');
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={closeDrawer}>
      <div className="evidence-drawer wide-drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="导出商业洞察报告">
        <div className="drawer-head">
          <div>
            <div className="kicker">COMMERCIAL REPORT EXPORT</div>
            <strong className="serif" style={{ fontSize: 16 }}>导出商业用户洞察与策略报告</strong>
          </div>
          <button type="button" className="btn btn-sm" onClick={closeDrawer}>
            <X size={14} /> 关闭
          </button>
        </div>

        <div className="drawer-body">
          <div className="card" style={{ background: 'var(--signal-soft)', borderColor: 'rgba(27,63,196,0.22)' }}>
            <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 4, color: 'var(--ink)' }}>
              {activeBundle.project.name}
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginBottom: 12 }}>
              Word `.docx` 报告自动嵌入 300 DPI 同色系统计图、研报页码引用表与主控口径说明，开箱即可发给团队或高管审阅。
            </div>

            <label style={{ display: 'flex', alignItems: 'flex-start', gap: 8, fontSize: 12.5, fontWeight: 600, cursor: 'pointer', marginBottom: 14 }}>
              <input
                type="checkbox"
                checked={includeAudit}
                onChange={(e) => setIncludeAudit(e.target.checked)}
                style={{ marginTop: 3 }}
              />
              <span>附带「研究方法论、样本防控评与数据口径说明附录」（记录控评识别日志与高赞人工复核轨迹）</span>
            </label>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-primary"
                style={{ flex: 1, justifyContent: 'center' }}
                disabled={downloading !== null}
                onClick={() => handleDownload('docx')}
              >
                <Download size={14} /> {downloading === 'docx' ? '正在渲染高清图表并打包 Word…' : '一键导出商业 Word 报告 (.docx)'}
              </button>
              <button
                type="button"
                className="btn"
                disabled={downloading !== null}
                onClick={() => handleDownload('md')}
              >
                <FileText size={14} /> {downloading === 'md' ? '导出中…' : '下载 Markdown (.md)'}
              </button>
            </div>
          </div>

          <div className="card" style={{ marginTop: 12 }}>
            <div className="card-header" style={{ marginBottom: 8 }}>
              <h3 className="card-title" style={{ fontSize: 13.5 }}>报告内容实时预览</h3>
              <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{markdown.length} 字</span>
            </div>
            {loading ? (
              <div style={{ color: 'var(--ink-muted)', fontSize: 13 }}>正在汇编最新研究数据…</div>
            ) : (
              <div className="md-preview" style={{ maxHeight: '55vh' }}>{markdown}</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
