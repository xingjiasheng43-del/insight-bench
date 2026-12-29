(function () {
  var existing = document.getElementById('insightbench-extractor-panel');
  if (existing) { existing.remove(); }

  var ORIGIN = '__INSIGHTBENCH_ORIGIN__';
  if (ORIGIN.indexOf('http') !== 0) { ORIGIN = 'http://127.0.0.1:8000'; }

  var host = location.hostname || '';
  var isXhs = host.indexOf('xiaohongshu') !== -1;
  var isWeibo = host.indexOf('weibo') !== -1;
  var isDouyin = host.indexOf('douyin') !== -1;
  var isZhihu = host.indexOf('zhihu') !== -1;
  var isBili = host.indexOf('bilibili') !== -1;
  var isEcom = host.indexOf('taobao') !== -1 || host.indexOf('tmall') !== -1 || host.indexOf('jd.com') !== -1;
  var platform = isXhs ? '小红书' : (isWeibo ? '微博' : (isDouyin ? '抖音' : (isZhihu ? '知乎' : (isBili ? 'B站' : (isEcom ? '电商评价' : '社媒网页')))));

  function cleanText(el) {
    return el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : '';
  }

  function parseLikes(raw) {
    if (!raw) return 0;
    var s = String(raw).trim();
    if (/^\d+(\.\d+)?万$/.test(s)) return Math.round(parseFloat(s) * 10000);
    var m = s.match(/\d+/);
    return m ? parseInt(m[0], 10) : 0;
  }

  function extractComments() {
    var items = [];
    var seen = {};
    function pushItem(author, text, likes, level, date) {
      if (!text || text.length < 2) return;
      var a = (author || platform + '用户').slice(0, 40);
      var key = a + '::' + text;
      if (seen[key]) return;
      seen[key] = true;
      items.push({
        platform: platform,
        level: level || '主评',
        author: a,
        likes: parseLikes(likes),
        date: (date || '').slice(0, 24),
        text: text
      });
    }

    if (isXhs) {
      var nodes = document.querySelectorAll('.comment-item, .parent-comment, .list-container .comment-inner-container, [class*="commentItem"]');
      nodes.forEach(function (node) {
        var textEl = node.querySelector('.note-text, .content, [class*="content"] span');
        var authorEl = node.querySelector('.author-wrapper .name, .name, [class*="author"]');
        var likeEl = node.querySelector('.like-wrapper .count, [class*="like"] .count, [class*="likeCount"]');
        var dateEl = node.querySelector('.date, .info .time, [class*="date"]');
        var isReply = node.className.indexOf('sub') !== -1 || !!node.closest('.reply-container, .sub-comment-list');
        pushItem(cleanText(authorEl), cleanText(textEl), cleanText(likeEl), isReply ? '回复' : '主评', cleanText(dateEl));
      });
    } else if (isWeibo) {
      var wNodes = document.querySelectorAll('.item1, .item2, [class*="CommentItem"], .con1');
      wNodes.forEach(function (node) {
        var textEl = node.querySelector('.text, [class*="text"]');
        var raw = cleanText(textEl);
        if (!raw || raw.length < 2) return;
        var author = '微博用户';
        var body = raw;
        var idx = raw.indexOf(':');
        var idxCn = raw.indexOf('：');
        var splitAt = (idx > 0 && idx < 22) ? idx : ((idxCn > 0 && idxCn < 22) ? idxCn : -1);
        if (splitAt > 0) {
          author = raw.slice(0, splitAt).trim();
          body = raw.slice(splitAt + 1).trim();
        }
        var likeEl = node.querySelector('[class*="like"] span, .woo-like-count');
        var isReply = node.className.indexOf('item2') !== -1 || !!node.closest('.list2');
        pushItem(author, body, cleanText(likeEl), isReply ? '回复' : '主评', '');
      });
    } else if (isDouyin) {
      var dNodes = document.querySelectorAll('[data-e2e="comment-item"], [class*="comment-item"]');
      dNodes.forEach(function (node) {
        var textEl = node.querySelector('[data-e2e="comment-text"], [class*="content"]');
        var authorEl = node.querySelector('[data-e2e="comment-username"], a[href*="user"]');
        var likeEl = node.querySelector('[data-e2e="comment-like-count"], [class*="like"] span');
        pushItem(cleanText(authorEl), cleanText(textEl), cleanText(likeEl), '主评', '');
      });
    } else if (isZhihu) {
      var zNodes = document.querySelectorAll('.CommentContent, .RichContent-inner');
      zNodes.forEach(function (el, idx) {
        var t = cleanText(el);
        if (t.length >= 4 && t.length <= 600) pushItem('知乎用户' + (idx + 1), t, 0, '主评', '');
      });
    } else if (isEcom) {
      var eNodes = document.querySelectorAll('[class*="comment-con"], [class*="Comment--content"], .tm-rate-fulltxt, .rate-grid td.tm-col-master');
      eNodes.forEach(function (el, idx) {
        var t = cleanText(el);
        if (t.length >= 4 && t.length <= 600) pushItem('买家' + (idx + 1), t, 0, '主评', '');
      });
    }

    if (items.length === 0) {
      var generic = document.querySelectorAll('[class*="comment"] p, [class*="comment"] .content, [class*="reply"] p, [class*="review"] p');
      generic.forEach(function (el, idx) {
        var t = cleanText(el);
        if (t.length >= 3 && t.length <= 500) pushItem('用户' + (idx + 1), t, 0, '主评', '');
      });
    }
    return items;
  }

  var comments = extractComments();
  var shortCount = comments.filter(function (c) { return c.text.replace(/\s+/g, '').length <= 10; }).length;
  var shortPct = comments.length ? Math.round((shortCount / comments.length) * 1000) / 10 : 0;

  var payload = {
    __insightbench__: 'v2',
    source: (document.title || platform + '评论提取').slice(0, 60),
    title: (document.title || platform + '评论提取').slice(0, 80),
    platform: platform,
    url: location.href,
    extracted_at: new Date().toISOString(),
    short_reply_pct: shortPct,
    items: comments
  };

  var panel = document.createElement('div');
  panel.id = 'insightbench-extractor-panel';
  panel.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:2147483647;width:370px;background:#F7F6F1;color:#14150F;border:1px solid #14150F;box-shadow:0 14px 36px rgba(20,21,15,0.26);font-family:system-ui,-apple-system,sans-serif;padding:16px;border-radius:8px;font-size:13px;line-height:1.5;';

  var warnHtml = shortPct >= 75 && comments.length >= 15
    ? '<div style="margin:8px 0;padding:7px 9px;background:#FCECE9;color:#AE3A28;border-left:3px solid #AE3A28;font-size:12px;border-radius:3px;">⚠ 短句占比 ' + shortPct + '%，送入洞察台后将自动隔离为「疑似控评/水军」样本。</div>'
    : '';

  panel.innerHTML =
    '<div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(20,21,15,0.12);padding-bottom:8px;margin-bottom:10px;">' +
      '<strong style="font-size:14px;color:#1B3FC4;">循证洞察台 v2 · 一键抓评</strong>' +
      '<button id="ib-close" style="border:none;background:transparent;cursor:pointer;font-size:18px;color:#5A5B52;">×</button>' +
    '</div>' +
    '<div>来源：<strong>' + platform + '</strong> ｜ 已提取：<strong>' + comments.length + ' 条</strong>（短句率 ' + shortPct + '%）</div>' +
    '<div style="font-size:12px;color:#5A5B52;margin-top:4px;">先向下滚动展开评论区再点击可抓取更全；支持跨窗直传免复制。</div>' +
    warnHtml +
    '<div style="display:flex;flex-direction:column;gap:8px;margin-top:12px;">' +
      '<button id="ib-push" style="width:100%;padding:9px 12px;background:#1B3FC4;color:#fff;border:none;border-radius:5px;cursor:pointer;font-weight:600;font-size:13px;">🚀 一键送入循证洞察台（免粘贴）</button>' +
      '<div style="display:flex;gap:8px;">' +
        '<button id="ib-copy" style="flex:1;padding:7px 10px;background:#fff;color:#14150F;border:1px solid rgba(20,21,15,0.22);border-radius:5px;cursor:pointer;font-size:12px;">复制 JSON（切回 Ctrl+V）</button>' +
        '<button id="ib-dl" style="padding:7px 10px;background:#fff;color:#14150F;border:1px solid rgba(20,21,15,0.22);border-radius:5px;cursor:pointer;font-size:12px;">下载文件</button>' +
      '</div>' +
    '</div>' +
    '<div id="ib-msg" style="margin-top:8px;font-size:12px;color:#17604A;"></div>';

  document.body.appendChild(panel);
  document.getElementById('ib-close').onclick = function () { panel.remove(); };

  var jsonStr = JSON.stringify(payload, null, 2);
  function copyFallback(msgText) {
    var msgEl = document.getElementById('ib-msg');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(jsonStr).then(function () {
        msgEl.textContent = msgText || ('✓ 已复制 ' + comments.length + ' 条评论，切回洞察台直接按 Ctrl+V 即可秒导！');
      }).catch(function () {
        legacyCopy(msgText);
      });
    } else {
      legacyCopy(msgText);
    }
  }
  function legacyCopy(msgText) {
    var ta = document.createElement('textarea');
    ta.value = jsonStr;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
    document.getElementById('ib-msg').textContent = msgText || ('✓ 已复制 ' + comments.length + ' 条评论，切回洞察台按 Ctrl+V 即可秒导！');
  }

  // Bypass site connect-src CSP via cross-window postMessage bridge with instant clipboard fallback
  document.getElementById('ib-push').onclick = function () {
    var msgEl = document.getElementById('ib-msg');
    if (comments.length === 0) {
      msgEl.style.color = '#AE3A28';
      msgEl.textContent = '当前页面未检测到评论，请先向下滚动展开评论区后重试。';
      return;
    }
    var targetWin = null;
    try {
      targetWin = window.open(ORIGIN + '/?bridge=1', 'insightbench_bridge');
    } catch (e) {
      targetWin = null;
    }
    if (!targetWin) {
      copyFallback('浏览器拦截了新窗口，已自动复制 JSON！切回洞察台直接按 Ctrl+V 即可秒导。');
      return;
    }
    msgEl.style.color = '#1B3FC4';
    msgEl.textContent = '正在跨窗传送 ' + comments.length + ' 条评论至循证洞察台…';
    var delivered = false;
    function onMsg(ev) {
      if (ev.data && ev.data.type === 'IB_BRIDGE_READY') {
        try {
          targetWin.postMessage({ type: 'IB_COMMENT_PAYLOAD', payload: payload }, '*');
        } catch (err) {}
      } else if (ev.data && ev.data.type === 'IB_BRIDGE_ACK') {
        delivered = true;
        window.removeEventListener('message', onMsg);
        msgEl.style.color = '#17604A';
        msgEl.textContent = '✓ 已成功直传 ' + comments.length + ' 条评论至循证洞察台！';
      }
    }
    window.addEventListener('message', onMsg);
    // Proactive pings in case the bridge tab was already open and listening
    var attempts = 0;
    var timer = setInterval(function () {
      attempts += 1;
      if (delivered) { clearInterval(timer); return; }
      try { targetWin.postMessage({ type: 'IB_COMMENT_PAYLOAD', payload: payload }, '*'); } catch (err) {}
      if (attempts >= 12) {
        clearInterval(timer);
        window.removeEventListener('message', onMsg);
        if (!delivered) {
          copyFallback('已尝试直传并同步复制到剪贴板：若洞察台未自动弹出，直接按 Ctrl+V 即可导入！');
        }
      }
    }, 400);
  };

  document.getElementById('ib-copy').onclick = function () { copyFallback(); };
  document.getElementById('ib-dl').onclick = function () {
    var blob = new Blob([jsonStr], { type: 'application/json;charset=utf-8' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'insightbench_' + platform + '_' + comments.length + '条.json';
    a.click();
    URL.revokeObjectURL(a.href);
    document.getElementById('ib-msg').textContent = '✓ 已下载 JSON 文件，直接拖进洞察台即可自动分析！';
  };
})();
