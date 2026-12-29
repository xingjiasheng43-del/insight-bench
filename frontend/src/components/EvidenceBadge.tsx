import React from 'react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export const EvidenceBadge: React.FC<{ code: string }> = ({ code }) => {
  const openEvidence = useWorkbenchStore((s) => s.openEvidence);
  if (!code) return null;
  return (
    <button
      type="button"
      className="ev-badge"
      onClick={(e) => {
        e.stopPropagation();
        openEvidence(code);
      }}
      title={`点击溯源查看 ${code} 原始研报页码或真实评论`}
    >
      ↗ {code}
    </button>
  );
};

export const EvidenceList: React.FC<{ codes?: string[] }> = ({ codes }) => {
  if (!codes || codes.length === 0) return null;
  return (
    <div className="ev-badge-list">
      {codes.map((c) => (
        <EvidenceBadge key={c} code={c} />
      ))}
    </div>
  );
};

/** Render assistant text turning `[R01-P2-001]` / `[C-042]` tokens into live clickable badges. */
export const RichEvidenceText: React.FC<{ text: string }> = ({ text }) => {
  const parts = text.split(/(`?\[(?:R\d+-P\d+(?:-\d+)?|C-\d+)\]`?)/g);
  return (
    <div style={{ whiteSpace: 'pre-wrap' }}>
      {parts.map((part, idx) => {
        const m = part.match(/^`?\[((?:R\d+-P\d+(?:-\d+)?|C-\d+))\]`?$/);
        if (m) {
          return <EvidenceBadge key={idx} code={m[1]} />;
        }
        // Parse **bold** and `code` inline spans cleanly
        const tokens = part.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
        return (
          <React.Fragment key={idx}>
            {tokens.map((tok, j) => {
              if (tok.startsWith('**') && tok.endsWith('**')) {
                return <strong key={j}>{tok.slice(2, -2)}</strong>;
              }
              if (tok.startsWith('`') && tok.endsWith('`')) {
                return <code key={j} className="inline-code">{tok.slice(1, -1)}</code>;
              }
              return <React.Fragment key={j}>{tok}</React.Fragment>;
            })}
          </React.Fragment>
        );
      })}
    </div>
  );
};
