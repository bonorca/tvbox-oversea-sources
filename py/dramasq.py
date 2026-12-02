# -*- coding: utf-8 -*-
"""
DramasQ (dramasq.io) 韩剧/台剧/日剧/美剧 - FongMi TV / OK影视 Python 源
每集通过 /drq/{id}/{ep} 拿到多条线路。线路按北美实测可靠度排序，并去掉北美被墙/连不上的线路。
仅依赖 requests + 标准库。
"""
import html as htmllib
import re
from urllib.parse import quote

import requests
from base.spider import Spider

# 北美实测 (2026-12)：魔都最稳最快；量子/U酷/暴风/新浪/光速/极速 被墙或连不上
LINES = [('mdzy', '魔都'), ('hnzy', '红牛'), ('jyzy', '金鹰'), ('ffzy', '非凡'), ('snzy', '索尼'), ('wjzy2', '无尽'), ('wjzy', '无尽'), ('ikzy', 'iKun'), ('yhzy', '樱花')]
BLOCKED = {'lzzy', 'ukzy', 'bfzy', 'xlzy', 'gszy', 'jszy'}


class Spider(Spider):
    HOST = 'https://dramasq.io'
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36'
    CLASSES = [('韩剧', 'kr'), ('台剧', 'tw'), ('日剧', 'jp'), ('美剧', 'us'), ('陆剧', 'cn')]

    def getName(self):
        return 'DramasQ'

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
        r = requests.get(self.HOST + path, headers=self.header, timeout=15)
        r.encoding = 'utf-8'
        return r

    def _cards(self, html):
        vods, seen = [], set()
        for m in re.finditer(r'<a href="/detail/(\d+)\.html">(.*?)</a>', html, re.S):
            vid, blk = m.group(1), m.group(2)
            title = re.search(r'alt="([^"]+)"', blk)
            if vid in seen or not title:
                continue
            seen.add(vid)
            year = re.search(r'class="icon-other">([^<]*)<', blk)
            vods.append({
                'vod_id': vid,
                'vod_name': htmllib.unescape(title.group(1)),
                'vod_pic': f'{self.HOST}/ssimg/{vid}.jpg',
                'vod_remarks': year.group(1).strip() if year else '',
            })
        return vods

    def homeContent(self, filter):
        return {'class': [{'type_name': n, 'type_id': i} for n, i in self.CLASSES]}

    def homeVideoContent(self):
        return {'list': self._cards(self._get('/type-tv/kr/').text)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        vods = self._cards(self._get(f'/type-tv/{tid}/?page={pg}').text)
        return {'list': vods, 'page': pg, 'pagecount': pg + 1 if vods else pg, 'limit': len(vods) or 72, 'total': 9999}

    def searchContent(self, key, quick, pg='1'):
        html = self._get(f'/search?q={quote(key)}').text
        vods = self._cards(html)
        for vid, title in re.findall(r'<a class="drama\s*" href="/detail/(\d+)\.html">([^<]+)</a>', html):
            if any(v['vod_id'] == vid for v in vods):
                continue
            m = re.match(r'(.*?)\s*(第\d+集.*)?$', htmllib.unescape(title).strip())
            vods.append({'vod_id': vid, 'vod_name': m.group(1), 'vod_pic': f'{self.HOST}/ssimg/{vid}.jpg',
                         'vod_remarks': m.group(2) or ''})
        return {'list': vods, 'page': int(pg)}

    def detailContent(self, ids):
        vid = ids[0]
        html = self._get(f'/detail/{vid}.html').text
        title = re.search(r'<title>([^<]+?)\s*-\s*DramasQ', html)
        eps = re.findall(rf'href="/vodplay/{vid}/(ep\d+)\.html"[^>]*>([^<]*)<', html)
        eps = sorted(set(eps), key=lambda e: int(e[0][2:]))
        desc = re.search(r'<meta name="description" content="([^"]*)"', html)
        # 每条线路列出全部集数；具体线路是否有这一集在播放时决定（没有就自动换下一条可靠线路）
        names = []
        for code, name in LINES:
            if name not in names:
                names.append(name)
        urls = ['#'.join(f'{t.strip() or e}${vid}/{e}@{name}' for e, t in eps) for name in names]
        return {'list': [{
            'vod_id': vid,
            'vod_name': htmllib.unescape(title.group(1)) if title else '',
            'vod_pic': f'{self.HOST}/ssimg/{vid}.jpg',
            'vod_content': htmllib.unescape(desc.group(1)) if desc else '',
            'vod_play_from': '$$$'.join(names),
            'vod_play_url': '$$$'.join(urls),
        }]}

    def playerContent(self, flag, id, vipFlags):
        h = {'User-Agent': self.UA}
        path, _, want = id.partition('@')
        try:
            plays = self._get(f'/drq/{path}').json().get('video_plays') or []
        except Exception:
            plays = []
        by_code = {}
        for p in plays:
            code = p.get('src_site') or ''
            if code in BLOCKED or not str(p.get('play_data', '')).startswith('http'):
                continue
            by_code.setdefault(code, p['play_data'])
        order = [c for c, n in LINES if n == want] + [c for c, _ in LINES]
        for code in order:
            if code in by_code:
                return {'parse': 0, 'url': by_code[code], 'header': h}
        if by_code:  # unknown but not blocked line
            return {'parse': 0, 'url': next(iter(by_code.values())), 'header': h}
        return {'parse': 1, 'url': f'{self.HOST}/vodplay/{path}.html', 'header': h}

    def localProxy(self, param):
        return None
