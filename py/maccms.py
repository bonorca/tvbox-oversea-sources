# -*- coding: utf-8 -*-
"""
通用 MacCMS 网站源 - FongMi TV / OK影视 Python 源（替代 FongMi 5.9 已不支持的 drpy 规则）
站点差异全部写在 ext(JSON) 里:
  host, classes("名$id#名$id"), list, search, detail (含 {tid}/{pg}/{wd}/{id} 占位), detail_re, play_re(两组: 线路, 集)
播放: 解析播放页 player_xxx 里的直链，拿不到直链时交给 App WebView 嗅探(parse=1)。
仅依赖 requests + 标准库。
"""
import base64
import html as htmllib
import json
import re
from urllib.parse import quote, unquote, urljoin

import requests
from base.spider import Spider


class Spider(Spider):
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36'

    def getName(self):
        return 'MacCMS'

    def init(self, extend=''):
        cfg = extend
        if isinstance(extend, str):
            try:
                cfg = json.loads(extend) if extend.strip().startswith('{') else {}
            except Exception:
                cfg = {}
        self.cfg = cfg or {}
        self.host = self.cfg.get('host', '').rstrip('/')
        self.header = {'User-Agent': self.UA, 'Referer': self.host + '/'}
        self.detail_re = re.compile(self.cfg.get('detail_re', r'/index\.php/vod/detail/id/(\d+)\.html'))
        self.play_re = re.compile(self.cfg.get('play_re', r'/index\.php/vod/play/id/\d+/sid/(\d+)/nid/(\d+)\.html'))

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _get(self, path):
        url = path if path.startswith('http') else self.host + path
        r = requests.get(url, headers=self.header, timeout=15)
        r.encoding = 'utf-8'
        return r.text, r.url

    def _items(self, html):
        vods, seen = [], set()
        for m in self.detail_re.finditer(html):
            vid = m.group(1)
            if vid in seen:
                continue
            # 取该链接附近的一段做解析
            start = html.rfind('<', 0, m.start())
            blk = html[start:start + 2500]
            title = re.search(r'title="([^"]+)"', blk) or re.search(r'alt="([^"]+)"', blk)
            pic = re.search(r'data-(?:original|src)="([^"]+)"', blk)
            if not title or not pic:
                continue
            seen.add(vid)
            remark = re.search(r'class="[^"]*(?:remarks|pic-text|public-list-prb|text-right|note)[^"]*"[^>]*>\s*([^<]{1,20})<', blk)
            vods.append({
                'vod_id': vid,
                'vod_name': htmllib.unescape(title.group(1)).strip(),
                'vod_pic': urljoin(self.host + '/', htmllib.unescape(pic.group(1))),
                'vod_remarks': remark.group(1).strip() if remark else '',
            })
        return vods

    def homeContent(self, filter):
        classes = []
        for part in self.cfg.get('classes', '').split('#'):
            if '$' in part:
                n, i = part.split('$', 1)
                classes.append({'type_name': n, 'type_id': i})
        return {'class': classes}

    def homeVideoContent(self):
        html, _ = self._get('/')
        return {'list': self._items(html)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        html, _ = self._get(self.cfg['list'].replace('{tid}', str(tid)).replace('{pg}', str(pg)))
        vods = self._items(html)
        return {'list': vods, 'page': pg, 'pagecount': pg + 1 if vods else pg, 'limit': len(vods) or 20, 'total': 9999}

    def searchContent(self, key, quick, pg='1'):
        html, _ = self._get(self.cfg['search'].replace('{wd}', quote(key)).replace('{pg}', str(pg)))
        return {'list': self._items(html), 'page': int(pg)}

    def detailContent(self, ids):
        vid = ids[0]
        html, url = self._get(self.cfg['detail'].replace('{id}', vid))
        name = re.search(r'<h1[^>]*>\s*(?:<[^>]+>\s*)*([^<]+)', html) or re.search(r'<title>([^<_\-|]+)', html)
        pic = re.search(r'data-(?:original|src)="([^"]+)"', html)
        desc = re.search(r'<meta name="description" content="([^"]*)"', html)
        lines = {}
        for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
            pm = self.play_re.search(m.group(1))
            if not pm:
                continue
            sid, nid = int(pm.group(1)), int(pm.group(2))
            text = re.sub(r'<[^>]+>', '', m.group(2)).strip() or f'第{nid}集'
            lines.setdefault(sid, {}).setdefault(nid, (text, urljoin(url, m.group(1))))
        froms, urls = [], []
        for sid in sorted(lines):
            eps = [f'{t}${u}' for _, (t, u) in sorted(lines[sid].items())]
            froms.append(f'线路{sid}')
            urls.append('#'.join(eps))
        return {'list': [{
            'vod_id': vid,
            'vod_name': htmllib.unescape(name.group(1)).strip() if name else '',
            'vod_pic': urljoin(self.host + '/', pic.group(1)) if pic else '',
            'vod_content': htmllib.unescape(desc.group(1)) if desc else '',
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }]}

    def playerContent(self, flag, id, vipFlags):
        h = {'User-Agent': self.UA, 'Referer': self.host + '/'}
        try:
            html, _ = self._get(id)
            m = re.search(r'player_\w+\s*=\s*(\{.*?\})\s*</script>', html, re.S)
            if m:
                p = json.loads(m.group(1))
                u, enc = p.get('url', ''), str(p.get('encrypt', '0'))
                if enc == '1':
                    u = unquote(u)
                elif enc == '2':
                    u = unquote(base64.b64decode(u + '=' * (-len(u) % 4)).decode('utf-8', 'ignore'))
                if u.startswith('http') and re.search(r'\.(m3u8|mp4)', u):
                    return {'parse': 0, 'url': u, 'header': h}
        except Exception:
            pass
        return {'parse': 1, 'url': id, 'header': h}

    def localProxy(self, param):
        return None
