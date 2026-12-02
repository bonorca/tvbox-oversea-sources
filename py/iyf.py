# -*- coding: utf-8 -*-
"""
爱壹帆 (iyf.tv) - FongMi TV / OK影视 Python 源
接口签名: vv = md5(publicKey + "&" + 小写query + "&" + privateKey)，公私钥从首页 injectJson 动态获取（会轮换）。
仅依赖 requests + 标准库。
"""
import hashlib
import json
import re
import time
from urllib.parse import quote, unquote

import requests
from base.spider import Spider


class Spider(Spider):
    HOST = 'https://www.iyf.tv'
    API = 'https://m10.iyf.tv'
    RANK = 'https://rankv21.iyf.tv'
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36'
    CLASSES = [('电影', '0,1,3'), ('电视剧', '0,1,4'), ('综艺', '0,1,5'), ('动漫', '0,1,6'), ('纪录片', '0,1,7'), ('体育', '0,1,95')]
    KEY_TTL = 600

    def getName(self):
        return '爱壹帆'

    def init(self, extend=''):
        self.header = {'User-Agent': self.UA, 'Referer': self.HOST + '/', 'Origin': self.HOST}
        self.pub = ''
        self.pk = ''
        self.region = 'US'
        self.key_time = 0

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ---------------- signing ----------------
    def _ensure(self):
        if not hasattr(self, 'header'):
            self.init()

    def _load_keys(self, force=False):
        self._ensure()
        if not force and self.pub and time.time() - self.key_time < self.KEY_TTL:
            return
        html = requests.get(self.HOST + '/', headers=self.header, timeout=15).text
        m = re.search(r'var injectJson = (\{.*?\});\s*\n', html, re.S)
        inj = json.loads(m.group(1))
        pc = inj['config'][0]['pConfig']
        self.pub = pc['publicKey']
        pk = pc['privateKey']
        self.pk = pk[0] if isinstance(pk, list) else pk
        for k, v in inj.items():
            if k.startswith('switch-region') and isinstance(v, list) and v:
                self.region = v[0].get('regionCode') or v[0].get('ipCountry') or self.region
                break
        self.key_time = time.time()

    def _sign(self, url):
        q = url.split('?', 1)[1] if '?' in url else ''
        parts = []
        for kv in q.split('&'):
            k, eq, v = kv.partition('=')
            parts.append(k + ('=' + unquote(v).replace('+', ' ') if eq else ''))
        s = '&'.join(parts).lower()
        vv = hashlib.md5(f'{self.pub}&{s}&{self.pk}'.encode('utf-8')).hexdigest()
        return url + ('&' if q else '?') + f'vv={vv}&pub={self.pub}'

    def _api(self, url):
        for attempt in range(2):
            self._load_keys(force=attempt > 0)
            try:
                r = requests.get(self._sign(url), headers=self.header, timeout=15)
                d = r.json().get('data') or {}
                if d.get('code') == 0:
                    return d.get('info') or []
            except Exception:
                pass
        return []

    # ---------------- helpers ----------------
    def _vod(self, it):
        remark = it.get('lastName') or ''
        if remark and remark.isdigit():
            remark = '更新至' + remark
        key = it.get('key') or ''
        if not key and re.fullmatch(r'[A-Za-z0-9]{8,14}', str(it.get('contxt') or '')):
            key = it['contxt']  # briefsearch 把视频 key 放在 contxt 字段
        return {
            'vod_id': key,
            'vod_name': it.get('title', ''),
            'vod_pic': it.get('image') or it.get('imgPath') or '',
            'vod_remarks': remark or (it.get('vipResource') or ''),
        }

    def _list(self, cid, pg):
        url = (f'{self.API}/api/list/Search?cinema=1&page={pg}&size=36&orderby=0&desc=1&cid={cid}'
               f'&isserial=-1&isIndex=-1&isfree=-1&isVertical=-1&v=1')
        info = self._api(url)
        if not info:
            return [], 0
        return [self._vod(x) for x in info[0].get('result') or []], info[0].get('recordcount') or 0

    def _playlist(self, vid):
        info = self._api(f'{self.API}/v3/video/languagesplaylist?cinema=1&vid={vid}&lsk=1&taxis=0&cid=0,1,3,19&v=1')
        eps = []
        for block in info:
            for p in block.get('playList') or []:
                if p.get('key'):
                    eps.append(f"{p.get('name') or '播放'}${p['key']}")
        return eps

    # ---------------- spider API ----------------
    def homeContent(self, filter):
        return {'class': [{'type_name': n, 'type_id': c} for n, c in self.CLASSES]}

    def homeVideoContent(self):
        vods, _ = self._list('0,1,4', 1)
        return {'list': vods[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        vods, total = self._list(tid, pg)
        return {'list': vods, 'page': pg, 'pagecount': max(1, (total + 35) // 36), 'limit': 36, 'total': total}

    def detailContent(self, ids):
        vid = ids[0]
        info = self._api(f'{self.API}/v3/video/detail?cinema=1&device=1&player=CkPlayer&tech=HLS&country=HU&lang=cns&v=1&id={vid}&region={self.region}')
        d = info[0] if info else {}
        froms, urls = [], []
        eps = self._playlist(vid)
        if eps:
            froms.append('爱壹帆')
            urls.append('#'.join(eps))
        for lang in (d.get('languageList') or [])[:3]:
            link = lang.get('link')
            if link and link != vid:
                leps = self._playlist(link)
                if leps:
                    froms.append(lang.get('title') or '其他语言')
                    urls.append('#'.join(leps))
        return {'list': [{
            'vod_id': vid,
            'vod_name': d.get('title', ''),
            'vod_pic': d.get('imgPath', ''),
            'type_name': d.get('videoType', '') or d.get('channel', ''),
            'vod_year': str(d.get('post_Year', '') or ''),
            'vod_area': d.get('regional', '') or '',
            'vod_actor': d.get('starring', '') or '',
            'vod_director': d.get('directed', '') or '',
            'vod_content': d.get('contxt', ''),
            'vod_remarks': d.get('updateweekly', '') or '',
            'vod_play_from': '$$$'.join(froms),
            'vod_play_url': '$$$'.join(urls),
        }]}

    def searchContent(self, key, quick, pg='1'):
        url = f'{self.RANK}/v3/list/briefsearch?tags={quote(key)}&orderby=4&page={pg}&size=36&desc=1&isserial=-1&v=1'
        info = self._api(url)
        vods = []
        for block in info:
            vods.extend(self._vod(x) for x in block.get('result') or [])
        return {'list': vods, 'page': int(pg)}

    def playerContent(self, flag, id, vipFlags):
        best = ''
        for a in (0, 1):  # 剧集 key 用 a=0，整片 key 用 a=1
            info = self._api(f'{self.API}/v3/video/play?cinema=1&id={id}&a={a}&lang=none&usersign=1&region={self.region}&device=1&isMasterSupport=1&v=1')
            for block in info:
                for p in (block or {}).get('flvPathList') or []:
                    if p.get('link'):  # 片头广告
                        continue
                    u = p.get('result') or p.get('rtmp') or ''
                    if p.get('isHls') and u:
                        best = u
                        break
                if best:
                    break
            if best:
                break
        return {'parse': 0, 'url': best, 'header': {'User-Agent': self.UA, 'Referer': self.HOST + '/'}}

    def localProxy(self, param):
        return None
