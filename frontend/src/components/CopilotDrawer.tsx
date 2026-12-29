import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, Download, Loader2, Send, Sparkles, Terminal, X } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { RichEvidenceText } from './EvidenceBadge';

const COMMERCIAL_CHIPS = [
  '水军和控评对好评率有多大水分？',
  '拆解用户最核心的吐槽痛点和小红书种草切入点',
  '剔除控评样本重新统计真实好评率',
  '列出防幻觉口径边界和研报勘误',
  '一键导出商业版 Word 报告',
];

export const CopilotDrawer: React.FC = () => {
  const {
    activeBundle,
    rightDrawer,
    closeDrawer,
    openDrawer,
    liveMessages,
    pendingToolCalls,
    chatBusy,
    llmStatus,
    sendChat,
  } = useWorkbenchStore();

  const [draft, setDraft] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (rightDrawer === 'copilot') {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [rightDrawer, liveMessages.length, pendingToolCalls.length]);

  if (rightDrawer !== 'copilot' || !activeBundle) return null;

  const tier = llmStatus?.active.tier || 'offline';
  const handleSend = () => {
    if (!draft.trim() || chatBusy) return;
    const msg = draft;
    setDraft('');
    sendChat(msg);
  };

  return (
    <div className="drawer-backdrop" onClick={closeDrawer}>
      <aside className="evidence-drawer copilot-drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="AI 商业研究副驾驶">
        <div className="drawer-head">
          <div>
            <div className="kicker" style={{ color: 'var(--signal)' }}>
              <Sparkles size={11} style={{ marginRight: 4, verticalAlign: '-1px' }} />
              AI INSIGHT COPILOT
            </div>
            <strong className="serif" style={{ fontSize: 15.5 }}>
              循证研究副驾驶
            </strong>
            <span className="pill" style={{ marginLeft: 8, fontSize: 10.5 }}>
              {tier === 'hosted' ? '云端托管 AI' : tier === 'byok' ? llmStatus?.active.model : '本地实证引擎'}
            </span>
          </div>
          <button type="button" className="btn btn-sm" onClick={closeDrawer}>
            <X size={14} /> 收起
          </button>
        </div>

        <div className="copilot-stream" style={{ flex: 1 }}>
          {liveMessages.length === 0 && (
            <div className="chat-bubble assistant">
              <div className="chat-role-tag">INSIGHTBENCH COPILOT</div>
              <div>
                你好！我已锁定<strong>「{activeBundle.project.name}」</strong>的全部研报页码与真实用户评论统计。
                <br />
                <br />
                你可以直接问我业务问题（例如水军水分、差评根因、小红书种草打法、竞品壁垒），我的每一条回答都会附上<strong>可点击核查的蓝色证据编号</strong>。
              </div>
            </div>
          )}

          {liveMessages.map((m) => (
            <div key={m.id} className={`chat-bubble ${m.role}`}>
              <div className="chat-role-tag">
                {m.role === 'user' ? 'YOU' : 'INSIGHTBENCH COPILOT'}
              </div>

              {m.role === 'assistant' && m.tool_calls && m.tool_calls.length > 0 && (
                <div className="tool-chain">
                  {m.tool_calls.map((tc, idx) => (
                    <div key={idx} className={`tool-step ${tc.status === 'error' ? 'error' : ''}`}>
                      {tc.status === 'error' ? (
                        <AlertCircle size={13} style={{ flexShrink: 0, marginTop: 2 }} />
                      ) : (
                        <CheckCircle2 size={13} style={{ flexShrink: 0, marginTop: 2, color: 'var(--ok)' }} />
                      )}
                      <div>
                        <span className="tool-step-name">{tc.name}</span>
                        <div>{tc.summary}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <RichEvidenceText text={m.content} />

              {m.role === 'assistant' && m.tool_calls?.some((t) => t.name === 'build_report_artifact') && (
                <div style={{ marginTop: 10 }}>
                  <button type="button" className="btn btn-sm btn-primary" onClick={() => openDrawer('export')}>
                    <Download size={12} /> 立即前往下载报告
                  </button>
                </div>
              )}
            </div>
          ))}

          {chatBusy && (
            <div className="chat-bubble assistant">
              <div className="chat-role-tag">
                <Loader2 size={11} className="spin" /> 正在调度实证引擎与推理…
              </div>
              {pendingToolCalls.length > 0 ? (
                <div className="tool-chain" style={{ borderBottom: 'none', marginBottom: 0, paddingBottom: 0 }}>
                  {pendingToolCalls.map((tc, idx) => (
                    <div key={idx} className="tool-step">
                      {tc.status === 'running' ? (
                        <Terminal size={13} style={{ flexShrink: 0, marginTop: 2, color: 'var(--signal)' }} />
                      ) : (
                        <CheckCircle2 size={13} style={{ flexShrink: 0, marginTop: 2, color: 'var(--ok)' }} />
                      )}
                      <div>
                        <span className="tool-step-name">{tc.name}</span>
                        <div>{tc.summary}</div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ color: 'var(--ink-muted)', fontSize: 12 }}>正在检索页码与评论数据…</div>
              )}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="copilot-composer">
          <div className="prompt-chips">
            {COMMERCIAL_CHIPS.map((c) => (
              <button
                key={c}
                type="button"
                className="prompt-chip"
                disabled={chatBusy}
                onClick={() => sendChat(c)}
              >
                {c}
              </button>
            ))}
          </div>
          <div className="composer-box">
            <textarea
              placeholder="直接提问商业问题，或下达去水军重算 / 改写指令…（Enter 发送）"
              value={draft}
              disabled={chatBusy}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />
            <button type="button" className="btn btn-primary" disabled={chatBusy || !draft.trim()} onClick={handleSend}>
              <Send size={14} />
            </button>
          </div>
        </div>
      </aside>
    </div>
  );
};
