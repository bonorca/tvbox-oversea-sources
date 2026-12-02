# -*- coding: utf-8 -*-
"""
两个BT (bttwoo.com) - FongMi TV / OK影视 Python 源
列表/详情/选集解析网页；播放返回 parse=1 + 播放页地址，由 App 内置 WebView 嗅探 m3u8
（网站用 WASM 在浏览器里解出地址，这里不逆向，交给 WebView 正常加载）。
仅依赖 requests + 标准库。
"""
import html as htmllib
import re
from urllib.parse import quote

import requests
from base.spider import Spider


class Spider(Spider):
    HOST = 'https://www.bttwoo.com'
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36'
    CLASSES = [('电影', '1'), ('电视剧', '2'), ('动漫', '3')]  # 站内"综艺"分类为空

    def getName(self):
        return '两个BT'

    def init(self, extend=''):
        self.header = {'User-Agent': self.UA, 'Referer': self.HOST + '/'}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _get(self, path):
        if not hasattr(self, 'header'):
            self.init()
        r = requests.get(path if path.startswith('http') else self.HOST + path, headers=self.header, timeout=15)
        r.encoding = 'utf-8'
        return r.text

    @staticmethod
    def _cards(html):
        vods, seen = [], set()
        # 卡片: <a href="/play/ID"> ... <img data-src=".." alt="标题"> ... （首页/分类/搜索结构略有不同，统一按此解析）
        for m in re.finditer(r'<a href="/play/([a-z0-9]+)"[^>]*>(.{0,6000}?)</a>', html, re.S):
            vid, blk = m.group(1), m.group(2)
            if vid in seen:
                continue
            title = re.search(r'<img[^>]*alt="([^"]+)"', blk)
            if not title:
                continue
            seen.add(vid)
            pic = re.search(r'data-src="([^"]+)"', blk)
            remark = re.search(r'<span class="absolute bottom-0[^"]*"[^>]*>\s*([^<]*?)\s*</span>', blk)
            vods.append({
                'vod_id': vid,
                'vod_name': htmllib.unescape(title.group(1)),
                'vod_pic': htmllib.unescape(pic.group(1)) if pic else '',
                'vod_remarks': remark.group(1) if remark else '',
            })
        return vods

    def homeContent(self, filter):
        return {'class': [{'type_name': n, 'type_id': i} for n, i in self.CLASSES]}

    def homeVideoContent(self):
        return {'list': self._cards(self._get('/'))[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        html = self._get(f'/filter?classify={tid}&page={pg}&sort_by=update_time&order=desc')
        total_pages = re.search(r'共\s*(\d+)\s*页', html)
        pc = int(total_pages.group(1)) if total_pages else pg + 1
        vods = self._cards(html)
        return {'list': vods, 'page': pg, 'pagecount': pc, 'limit': len(vods) or 24, 'total': pc * (len(vods) or 24)}

    def detailContent(self, ids):
        vid = ids[0]
        html = self._get(f'/play/{vid}')
        title = re.search(r'<title>([^<]+)</title>', html)
        name = title.group(1) if title else ''
        name = re.sub(r'\s*-\s*第[^-]*-\s*两个BT影视\s*$|\s*-\s*两个BT影视\s*$', '', name).strip()
        name = re.sub(r'\s*-\s*第\S+集\s*$', '', name)
        pic = re.search(r'<meta property="og:image" content="([^"]+)"', html)
        desc = re.search(r'<meta property="og:description" content="([^"]*)"', html)
        lines = re.findall(r"lineName:\s*'([^']*)',\s*episodeCount:\s*(\d+)", html)
        eps = {}
        for m in re.finditer(r'<a href="(/play/[^"]+)"[^>]*?data-line="(\d+)" data-episode="(\d+)"', html):
            href, line, ep = m.group(1), int(m.group(2)), int(m.group(3))
            eps.setdefault(line, {})[ep] = href
        froms, urls = [], []
        for line in sorted(eps):
            lname = lines[line - 1][0] if line - 1 < len(lines) else f'线路{line}'
            items = [f'第{ep}集${self.HOST}{eps[line][ep]}' for ep in sorted(eps[line])]
            if len(items) == 1:
                items = [f'正片${self.HOST}{eps[line][min(eps[line])]}']
            froms.append(lname or f'线路{line}')
            urls.append('#'.join(items))
        if not urls:
            froms, urls = ['两个BT'], [f'正片${self.HOST}/play/{vid}']
        return {'list': [{
            'vod_id': vid,
            'vod_name': htmllib.unescape(name),
            'vod_pic': htmllib.unescape(pic.group(1)) if pic else '',
            'vod_content': htmllib.unescape(desc.group(1)) if desc else '',
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }]}

    def searchContent(self, key, quick, pg='1'):
        html = self._get(f'/search?q={quote(key)}&page={pg}')
        return {'list': self._cards(html), 'page': int(pg)}

    def playerContent(self, flag, id, vipFlags):
        # parse=1: App 用 WebView 打开播放页并嗅探真实 m3u8
        return {'parse': 1, 'url': id, 'header': {'User-Agent': self.UA, 'Referer': self.HOST + '/'}}

    def localProxy(self, param):
        return None
