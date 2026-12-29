import React, { useEffect, useRef, useState } from 'react';
import {
  Bookmark,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardPaste,
  Copy,
  KeyRound,
  Loader2,
  Play,
  UploadCloud,
  X,
} from 'lucide-react';
import { api } from '../api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export const Modals: React.FC = () => {
  const { modal, setModal } = useWorkbenchStore();
  if (!modal) return null;

  return (
    <div className="modal-backdrop" onClick={() => setModal(null)}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()} role="dialog">
        {modal === 'newProject' && <NewProjectModal onClose={() => setModal(null)} />}
        {modal === 'omniIngest' && <OmniIngestModal onClose={() => setModal(null)} />}
        {modal === 'bookmarklet' && <BookmarkletModal onClose={() => setModal(null)} />}
        {modal === 'llmSettings' && <LLMSettingsModal onClose={() => setModal(null)} />}
      </div>
    </div>
  );
};

const QUICK_CATEGORIES = ['美妆护肤', '新式茶饮', '3C数码', '智能眼镜', '母婴宠物', '消费电子', '通用消费品'];

const NewProjectModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const { createNewProject, showToast } = useWorkbenchStore();
  const [name, setName] = useState('');
  const [brand, setBrand] = useState('');
  const [category, setCategory] = useState('美妆护肤');
  const [desc, setDesc] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await createNewProject({
        name: name.trim(),
        category: category.trim() || '通用消费品',
        brand_name: brand.trim() || name.trim(),
        description: desc.trim(),
      });
    } catch (err: unknown) {
      showToast((err as Error).message, 'err');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="modal-head">
        <div>
          <div className="kicker">NEW INSIGHT PROJECT</div>
          <strong className="serif" style={{ fontSize: 16 }}>新建商业洞察项目</strong>
        </div>
        <button type="button" className="btn btn-sm" onClick={onClose}><X size={14} /></button>
      </div>
      <form className="modal-body" onSubmit={submit}>
        <div className="field">
          <label>分析主题 / 项目名称 *</label>
          <input
            type="text"
            required
            autoFocus
            placeholder="例如：霸王茶姬春季新品上市口碑与策略"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div className="field">
          <label>目标品牌 / 产品名（用于自动识别品牌自然讨论）</label>
          <input
            type="text"
            placeholder="例如：霸王茶姬 / 珀莱雅（留空则同项目名）"
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
          />
        </div>
        <div className="field">
          <label>所属品类（AI 运行时还会按评论自动扩充专属痛点词库）</label>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
            {QUICK_CATEGORIES.map((c) => (
              <button
                key={c}
                type="button"
                className={`btn btn-sm ${category === c ? 'btn-primary' : ''}`}
                onClick={() => setCategory(c)}
              >
                {c}
              </button>
            ))}
          </div>
          <input
            type="text"
            placeholder="也可直接输入任意细分品类，如：宠物冻干 / 便携咖啡机"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          />
        </div>
        <div className="field">
          <label>本次最想解决的商业问题（可选）</label>
          <textarea
            style={{ minHeight: 62, fontFamily: 'inherit' }}
            placeholder="例如：定位 200 元价格带差评主因，并给出小红书 38 节种草切入点…"
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? '创建中…' : '下一步：投递资料 →'}
          </button>
        </div>
      </form>
    </>
  );
};

const OmniIngestModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const { ingestAuto, ingestBusy, setModal } = useWorkbenchStore();
  const [dragOver, setDragOver] = useState(false);
  const [rawText, setRawText] = useState('');
  const [sourceName, setSourceName] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const res = await ingestAuto({ files: Array.from(fileList) });
    if (res.some((r) => r.kind !== 'error')) onClose();
  };

  const handlePaste = async () => {
    if (!rawText.trim()) return;
    const res = await ingestAuto({ raw_text: rawText, source_name: sourceName.trim() || '粘贴补充资料' });
    if (res.some((r) => r.kind !== 'error')) onClose();
  };

  return (
    <>
      <div className="modal-head">
        <div>
          <div className="kicker">OMNI-DROPZONE · 零配置补充资料</div>
          <strong className="serif" style={{ fontSize: 16 }}>补充研报文档或社媒评论（自动识别与分层）</strong>
        </div>
        <button type="button" className="btn btn-sm" onClick={onClose}><X size={14} /></button>
      </div>
      <div className="modal-body">
        <div
          className={`omni-dropzone compact ${dragOver ? 'drag-over' : ''}`}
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
          onClick={() => fileRef.current?.click()}
        >
          <input
            ref={fileRef}
            type="file"
            multiple
            accept=".pdf,.docx,.md,.txt,.csv,.xlsx,.xls,.json"
            style={{ display: 'none' }}
            onChange={(e) => handleFiles(e.target.files)}
          />
          {ingestBusy ? <Loader2 size={22} className="spin" color="var(--signal)" /> : <UploadCloud size={22} color="var(--signal)" />}
          <div style={{ fontWeight: 700, fontSize: 14, marginTop: 6 }}>
            {ingestBusy ? '正在自动解析与分层…' : '拖入或点击选择任意 PDF / Word / Excel / CSV / JSON'}
          </div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 2 }}>
            系统将自动区分研报与评论，并自动标记疑似水军控评源
          </div>
        </div>

        <div style={{ marginTop: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
            <label style={{ fontSize: 12.5, fontWeight: 600 }}>
              <ClipboardPaste size={13} style={{ verticalAlign: '-2px', marginRight: 4 }} />
              或直接粘贴评论文本 / 小书签数据包
            </label>
            <button type="button" className="btn btn-sm" onClick={() => setModal('bookmarklet')}>
              <Bookmark size={12} /> 获取免安装一键抓评小书签
            </button>
          </div>
          <input
            type="text"
            placeholder="可选：备注来源（如：小红书竞品实测帖）"
            value={sourceName}
            onChange={(e) => setSourceName(e.target.value)}
            style={{ width: '100%', height: 32, padding: '0 10px', border: '1px solid var(--line-strong)', borderRadius: 4, marginBottom: 8 }}
          />
          <textarea
            style={{ width: '100%', minHeight: 92, padding: 10, border: '1px solid var(--line-strong)', borderRadius: 4 }}
            placeholder={'直接粘贴评论区文本（每行一条）或小书签 JSON…'}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
          />
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 12 }}>
          <button type="button" className="btn" onClick={onClose}>关闭</button>
          <button type="button" className="btn btn-primary" disabled={ingestBusy || !rawText.trim()} onClick={handlePaste}>
            {ingestBusy ? '导入中…' : '智能解析并导入'}
          </button>
        </div>
      </div>
    </>
  );
};

const BookmarkletModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const { showToast } = useWorkbenchStore();
  const [bmInfo, setBmInfo] = useState<{ origin: string; bookmarklet_uri: string; instructions: string[] } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.getBookmarklet().then(setBmInfo).catch(() => {});
  }, []);

  const copyCode = async () => {
    if (!bmInfo?.bookmarklet_uri) return;
    try {
      await navigator.clipboard.writeText(bmInfo.bookmarklet_uri);
      setCopied(true);
      showToast('已复制小书签代码，可在浏览器新建书签并将代码粘贴到「网址/URL」栏', 'ok');
      setTimeout(() => setCopied(false), 2500);
    } catch {
      showToast('复制失败，请直接拖拽蓝色按钮到书签栏', 'err');
    }
  };

  return (
    <>
      <div className="modal-head">
        <div>
          <div className="kicker">ZERO-INSTALL WEB EXTRACTOR v2</div>
          <strong className="serif" style={{ fontSize: 16 }}>免安装浏览器一键抓评（支持跨窗直传）</strong>
        </div>
        <button type="button" className="btn btn-sm" onClick={onClose}><X size={14} /></button>
      </div>
      <div className="modal-body">
        <div className="card" style={{ background: 'var(--signal-soft)', borderColor: 'rgba(27,63,196,0.26)' }}>
          <div style={{ fontWeight: 700, color: 'var(--signal)', marginBottom: 6 }}>
            支持小红书、微博、抖音网页版、知乎与主流电商商品评价页
          </div>
          <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginBottom: 12 }}>
            纯使用你本人已登录浏览器视图，点一下即可跨窗直传到本工作台（<code>{bmInfo?.origin || window.location.origin}</code>）并自动识别水军控评，无需安装任何插件。
          </div>

          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            {bmInfo && (
              <a
                href={bmInfo.bookmarklet_uri}
                className="bookmarklet-drag"
                onClick={(e) => {
                  e.preventDefault();
                  showToast('请按住鼠标左键，把这个蓝色按钮拖到浏览器顶部的书签栏里（按 Ctrl+Shift+B 可显示书签栏）', 'info');
                }}
              >
                <Bookmark size={14} /> 循证一键抓评（按住拖到书签栏）
              </a>
            )}
            <button type="button" className="btn" onClick={copyCode}>
              {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? '已复制书签代码' : '复制书签代码（手动添加）'}
            </button>
          </div>
        </div>

        <ol style={{ margin: '12px 0 16px', paddingLeft: 20, fontSize: 13, lineHeight: 1.85, color: 'var(--ink)' }}>
          {(bmInfo?.instructions || []).map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button type="button" className="btn btn-primary" onClick={onClose}>我知道了</button>
        </div>
      </div>
    </>
  );
};

const LLMSettingsModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const { llmStatus, byok, updateByok, showToast } = useWorkbenchStore();
  const presets = llmStatus?.presets || [];
  const matchedPreset = presets.find((p) => p.base_url === byok.base_url) || presets[0];

  const [selectedId, setSelectedId] = useState(matchedPreset?.id || 'deepseek');
  const [baseUrl, setBaseUrl] = useState(byok.base_url || matchedPreset?.base_url || 'https://api.deepseek.com/v1');
  const [apiKey, setApiKey] = useState(byok.api_key);
  const [model, setModel] = useState(byok.model || matchedPreset?.default_model || 'deepseek-chat');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testMsg, setTestMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const selectProvider = (p: { id: string; base_url: string; default_model: string }) => {
    setSelectedId(p.id);
    setBaseUrl(p.base_url);
    setModel(p.default_model);
    setTestMsg(null);
  };

  const handleTest = async () => {
    if (!baseUrl || !apiKey) return;
    setTesting(true);
    setTestMsg(null);
    const res = await api.testLlm({ base_url: baseUrl, api_key: apiKey, model });
    setTesting(false);
    setTestMsg({
      ok: res.ok,
      text: res.ok ? `连通成功（${res.model} 已就绪）` : `连通失败：${res.error}`,
    });
  };

  const handleSave = async () => {
    const cleanedKey = apiKey.trim();
    await updateByok(
      cleanedKey
        ? { base_url: baseUrl.trim(), api_key: cleanedKey, model: model.trim() }
        : { base_url: '', api_key: '', model: '' },
    );
    showToast(cleanedKey ? `已启用自有大模型（${model}），不限额度` : '已切回系统默认 AI 引擎', 'ok');
    onClose();
  };

  const tier = llmStatus?.active.tier || 'offline';

  return (
    <>
      <div className="modal-head">
        <div>
          <div className="kicker">AI ENGINE SETTINGS</div>
          <strong className="serif" style={{ fontSize: 16 }}>AI 引擎状态与个人 Key 极速配置</strong>
        </div>
        <button type="button" className="btn btn-sm" onClick={onClose}><X size={14} /></button>
      </div>
      <div className="modal-body">
        <div className="card" style={{ background: 'var(--card-subtle)', marginBottom: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 13.5 }}>
            <span className={`tier-dot ${tier}`} />
            {tier === 'byok'
              ? `当前使用：自有 API Key（${llmStatus?.active.model} · 无限额度）`
              : tier === 'hosted'
                ? `当前使用：云端托管 AI 模型（今日已用 ${llmStatus?.active.quota_used}/${llmStatus?.active.quota_limit} 次）`
                : '当前使用：本地 Python 实证统计引擎（零 Key 免费可用）'}
          </div>
          <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 4 }}>{llmStatus?.active.note}</div>
        </div>

        <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 8 }}>
          1. 选择你的大模型服务商（如需不限量或解锁深度 AI 归纳）
        </div>
        <div className="provider-grid">
          {presets.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`provider-tile ${selectedId === p.id ? 'active' : ''}`}
              onClick={() => selectProvider(p)}
            >
              <div style={{ fontWeight: 700, fontSize: 13 }}>{p.name}</div>
              <div style={{ fontSize: 11, color: 'var(--ink-muted)', marginTop: 2 }}>{p.note}</div>
            </button>
          ))}
        </div>

        <div className="field" style={{ marginTop: 14 }}>
          <label>
            <KeyRound size={12} style={{ verticalAlign: '-1px', marginRight: 4 }} />
            2. 粘贴 API Key（仅存在你的浏览器本地，服务器绝不保存）
          </label>
          <input
            type="password"
            placeholder="sk-..."
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
          />
        </div>

        <button
          type="button"
          className="btn btn-sm"
          style={{ marginBottom: 12 }}
          onClick={() => setShowAdvanced((v) => !v)}
        >
          自定义接口地址与模型名（可选） {showAdvanced ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
        </button>

        {showAdvanced && (
          <div className="grid-2" style={{ gap: 10, marginBottom: 10 }}>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>OpenAI 兼容 Base URL</label>
              <input type="text" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>模型名称</label>
              <input type="text" value={model} onChange={(e) => setModel(e.target.value)} />
            </div>
          </div>
        )}

        {testMsg && (
          <div
            style={{
              padding: '8px 10px',
              marginBottom: 12,
              borderRadius: 4,
              fontSize: 12.5,
              background: testMsg.ok ? 'var(--ok-soft)' : 'var(--risk-soft)',
              color: testMsg.ok ? 'var(--ok)' : 'var(--risk)',
            }}
          >
            {testMsg.text}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
          {byok.api_key ? (
            <button
              type="button"
              className="btn"
              onClick={() => {
                setApiKey('');
                setTestMsg(null);
              }}
            >
              清空 Key（切回系统默认）
            </button>
          ) : <span />}
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn" disabled={testing || !apiKey.trim()} onClick={handleTest}>
              <Play size={13} /> {testing ? '测速中…' : '测试连通'}
            </button>
            <button type="button" className="btn btn-primary" onClick={handleSave}>
              <CheckCircle2 size={13} /> 保存并应用
            </button>
          </div>
        </div>
      </div>
    </>
  );
};
