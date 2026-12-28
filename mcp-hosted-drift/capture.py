"""Part B capture for the hosted MCP drift plan (draft, not frozen, never run against a live server).

Once a week, for each server on a frozen list, it asks for the tool list, saves the reply as received and records what
happened. It can send five things and nothing else: initialize, notifications/initialized, tools/list, a session close,
and one read-only registry query. It never calls a tool, signs in, follows a redirect or gets around a refusal.

  python3 -I capture.py check --settings settings.json --servers _work/servers.json              # contacts nothing
  python3 -I capture.py run   --settings settings.json --servers _work/servers.json --out _work/data --live

"run" refuses to start unless --live is given, every owner decision in settings.json is filled in and today is inside
the capture window. It can be scheduled every day: a read is due every read_every_days days from first_day, and on other
days it stops without contacting anyone. If the machine was off, the read runs up to late_days later under the same label.
Standard library only.

servers.json: [{"id": registry name, "url": https address, "group": "random" or "well-known", "registry_version": "1.0.0"}]
Output, where DAY is the day the read was due: visits/DAY.jsonl (one row per attempt), days/DAY.json (summary),
raw/HASH.json.gz (replies), state.json.
"""
import argparse, datetime as dt, gzip, hashlib, heapq, http.client, ipaddress, json, os, random, socket, sys, time
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

METHODS = {'initialize', 'notifications/initialized', 'tools/list'}      # the only messages this script can send
OLD, NEW = '2025-06-18', '2026-07-28'                                    # second one has no initialize step
MODERN_ERRORS = {-32601, -32020, -32021, -32022}
OWNER = ('where_it_runs', 'identify_as', 'first_day', 'last_day', 'publish', 'live_approved_by_owner')
REFUSED = {401, 402, 403, 407, 451}
RETRY = {408, 500, 502, 503, 504, 520, 521, 522, 523, 524, 525, 526, 530}
REGISTRY = 'https://registry.modelcontextprotocol.io/v0.1/servers'


class Clock:
    now = staticmethod(lambda: dt.datetime.now(dt.timezone.utc))
    def wait_until(self, t):
        s = (t - self.now()).total_seconds()
        if s > 0: time.sleep(s)


class Stop(Exception):
    """A visit that ended without a tool list."""
    def __init__(self, outcome, **info): self.outcome, self.info = outcome, info


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None


OPENER = urllib.request.build_opener(NoRedirect)
canon = lambda o: json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
sha = lambda s: hashlib.sha256(s if isinstance(s, bytes) else s.encode('utf-8', 'surrogatepass')).hexdigest()


def fingerprint(tools):
    """Same four parts per tool as R5's detect.py, with keys and tool order normalized."""
    part = lambda t: [t['name'], t.get('description') or '', t.get('inputSchema'), t.get('outputSchema'), t.get('annotations')]
    return sha(canon(sorted((part(t) for t in tools), key=canon)))


def check_url(u, allow_local=False):
    """https and public addresses only, because the list comes from strangers' registry entries."""
    p = urllib.parse.urlsplit(u)
    if allow_local and p.hostname == '127.0.0.1': return
    if p.scheme != 'https' or not p.hostname or p.username or p.password or '{' in u: raise Stop('blocked_url')
    try: found = {i[4][0] for i in socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)}
    except OSError: return                                               # the request itself will fail and be recorded
    if any(not ipaddress.ip_address(a.split('%')[0]).is_global for a in found): raise Stop('blocked_url')


class Client:
    """One visit to one server."""
    def __init__(self, url, cfg):
        self.url, self.cfg, self.n, self.session, self.version = url, cfg, 0, None, None
        self.me = {'name': cfg['client_name'], 'version': '0.1'}
        self.ua = cfg['client_name'] + '/0.1' + ('' if cfg['identify_as'] in (None, 'generic') else f" (+{cfg['identify_as']})")

    def send(self, method, params=None, notify=False):
        if method not in METHODS: raise SystemExit(f'refusing to send {method}')
        msg = {'jsonrpc': '2.0', 'method': method}
        if params is not None: msg['params'] = params
        if not notify: self.n += 1; msg['id'] = self.n
        h = {'User-Agent': self.ua, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if self.version: h['MCP-Protocol-Version'] = self.version
        if self.version == NEW: h['Mcp-Method'] = method
        if self.session: h['Mcp-Session-Id'] = self.session
        self.requests = getattr(self, 'requests', 0) + 1
        req = urllib.request.Request(self.url, canon(msg).encode(), h, method='POST')
        try:
            with OPENER.open(req, timeout=self.cfg['timeout_s']) as f:
                if notify: return None
                sid = f.headers.get('Mcp-Session-Id')
                if sid and self.version != NEW: self.session = sid
                text, reply = self.read(f, msg['id'])
        except urllib.error.HTTPError as e:
            if notify and e.code not in REFUSED | {429}: return None
            body = e.read(4000).decode('utf-8', 'replace')
            try: code = json.loads(body)['error']['code']
            except Exception: code = None
            if e.code in REFUSED: raise Stop('refused', http=e.code)
            if e.code == 429: raise Stop('too_often', http=429)
            if 300 <= e.code < 400:
                raise Stop('redirect', http=e.code, to_host=urllib.parse.urlsplit(e.headers.get('Location') or '').hostname)
            raise Stop('retryable' if e.code in RETRY else 'http_error', http=e.code, rpc=code)
        except (OSError, http.client.HTTPException) as e:                # URLError, timeouts, resets, TLS
            raise Stop('retryable', error=type(getattr(e, 'reason', e)).__name__)
        if not isinstance(reply, dict): raise Stop('bad_reply')
        if 'error' in reply: raise Stop('rpc_error', rpc=(reply['error'] or {}).get('code') if isinstance(reply['error'], dict) else None)
        if not isinstance(reply.get('result'), dict): raise Stop('bad_reply')
        return text, reply['result']

    def read(self, f, rid):
        cap, end = self.cfg['max_bytes'], time.monotonic() + self.cfg['timeout_s'] * 2
        if 'event-stream' not in (f.headers.get('Content-Type') or ''):
            b = b''
            while chunk := f.read1(65536):
                b += chunk
                if len(b) > cap: raise Stop('too_large')
                if time.monotonic() > end: raise Stop('retryable', error='SlowReply')
            t = b.decode('utf-8', 'replace')
            try: return t, json.loads(t)
            except ValueError: raise Stop('bad_reply')
        size, data = 0, []
        while time.monotonic() < end:
            line = f.readline(cap + 1); size += len(line)
            if size > cap: raise Stop('too_large')
            s = line.decode('utf-8', 'replace').rstrip('\r\n')
            if s.startswith('data:'): data.append(s[5:].removeprefix(' '))
            elif not s and data:
                t, data = '\n'.join(data), []
                try: j = json.loads(t)
                except ValueError: j = None
                if isinstance(j, dict) and j.get('id') == rid: return t, j
            if not line: raise Stop('bad_reply')
        raise Stop('retryable', error='StreamTimeout')

    def modern(self):
        return {'_meta': {'io.modelcontextprotocol/protocolVersion': NEW, 'io.modelcontextprotocol/clientInfo': self.me,
                          'io.modelcontextprotocol/clientCapabilities': {}}}

    def fetch(self, era=None):
        """Returns the reply texts and what they say. `era` is the protocol that worked last time."""
        pages, info, first = [], {}, None
        try:
            if era != NEW:
                try:
                    text, first = self.send('initialize', {'protocolVersion': OLD, 'capabilities': {}, 'clientInfo': self.me})
                    self.version = str(first.get('protocolVersion') or OLD)[:20]
                    self.send('notifications/initialized', notify=True); pages.append(text)
                except Stop as e:
                    if first is not None or e.info.get('rpc') not in MODERN_ERRORS: raise
            if first is None: self.version = NEW
            tools, cursor, count = [], None, 0
            while True:
                p = {'cursor': cursor} if cursor else {}
                if self.version == NEW: p |= self.modern()
                text, r = self.send('tools/list', p); pages.append(text); count += 1
                if not isinstance(r.get('tools'), list): raise Stop('bad_reply')
                tools += r['tools']; cursor = r.get('nextCursor')
                if not cursor: break
                if count >= self.cfg['max_pages']: raise Stop('too_many_pages')
            if not all(isinstance(t, dict) and isinstance(t.get('name'), str) for t in tools): raise Stop('bad_reply')
            src = first if first is not None else (r.get('_meta') or {})
            si = src.get('serverInfo') if first is not None else src.get('io.modelcontextprotocol/serverInfo')
            si = si if isinstance(si, dict) else {}
            ins = first.get('instructions') if first else None
            names = [t['name'] for t in tools]
            info = dict(fp=fingerprint(tools), tools=len(tools), pages=count, duplicate_names=len(names) - len(set(names)),
                        server_name=si.get('name'), server_version=si.get('version'), protocol=self.version,
                        titles_sha=sha(canon(sorted(([t['name'], t.get('title')] for t in tools), key=canon))),
                        instructions_sha=sha(ins) if isinstance(ins, str) else None, ttl_ms=r.get('ttlMs'))
            return pages, info
        finally:
            if self.session: self.close()

    def close(self):
        """The older protocol asks clients to end a session they were given."""
        self.requests += 1
        try: OPENER.open(urllib.request.Request(self.url, headers={'User-Agent': self.ua, 'Mcp-Session-Id': self.session,
                         'MCP-Protocol-Version': self.version or OLD}, method='DELETE'), timeout=self.cfg['timeout_s']).close()
        except (OSError, http.client.HTTPException): pass


def registry_versions(names, since, cfg, url=REGISTRY):
    """Latest registry version for listed servers that changed since `since`. Reads the public listing, nothing else."""
    out, cursor, pages = {}, None, 0
    ua = {'User-Agent': Client('', cfg).ua}
    while pages < cfg['registry_max_pages']:
        q = {'limit': 100, 'updated_since': since} | ({'cursor': cursor} if cursor else {})
        with OPENER.open(urllib.request.Request(url + '?' + urllib.parse.urlencode(q), headers=ua), timeout=60) as f: d = json.load(f)
        for x in d.get('servers') or []:
            m = (x.get('_meta') or {}).get('io.modelcontextprotocol.registry/official') or {}
            if x['server']['name'] in names and m.get('isLatest'): out[x['server']['name']] = x['server'].get('version')
        cursor, pages = (d.get('metadata') or {}).get('nextCursor'), pages + 1
        if not cursor: return out
    raise OSError('registry listing did not end')


def settings(path, servers_path):
    """The frozen settings, plus two things that can change after the freeze and are kept beside the server list, out of git:
    the owner's go-ahead for live runs, and owners who asked to be left out."""
    cfg, f = json.loads(Path(path).read_text()), Path(servers_path).parent / 'local.json'
    local = json.loads(f.read_text()) if f.exists() else {}
    if set(local) - {'live_approved_by_owner', 'opted_out'}: raise SystemExit('local.json may only hold live_approved_by_owner and opted_out')
    return cfg | {'live_approved_by_owner': local.get('live_approved_by_owner') is True, 'opted_out': cfg['opted_out'] + local.get('opted_out', [])}


def due(cfg, today):
    """The read that is due today, named by its planned day, or None."""
    first, last = dt.date.fromisoformat(cfg['first_day']), dt.date.fromisoformat(cfg['last_day'])
    k, late = divmod((today - first).days, cfg['read_every_days']); planned = first + dt.timedelta(days=k * cfg['read_every_days'])
    return planned if k >= 0 and planned <= last and late <= cfg['late_days'] else None


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp'); tmp.write_text(json.dumps(obj, indent=1)); os.replace(tmp, path)


class Day:
    """Runs one read of the whole list. The clock, addresses and registry are passed in so tests can replace them."""
    def __init__(self, cfg, servers, out, clock=None, registry=registry_versions, allow_local=False):
        self.cfg, self.out, self.clock, self.registry, self.local = cfg, Path(out), clock or Clock(), registry, allow_local
        self.servers = {s['id']: s for s in servers}
        if len(self.servers) != len(servers): raise SystemExit('servers.json lists an id twice')
        self.start = self.clock.now(); planned = due(cfg, self.start.date())
        if planned is None: raise SystemExit('no read is due today')
        self.day = planned.isoformat(); self.queue, self.seq = [], 0
        self.number = (planned - dt.date.fromisoformat(cfg['first_day'])).days // cfg['read_every_days']
        f = self.out / 'state.json'; self.state = json.loads(f.read_text()) if f.exists() else {'servers': {}, 'registry_since': None}
        self.log = self.out / 'visits' / f'{self.day}.jsonl'

    def later(self, minutes, kind, sid, **kw):
        self.seq += 1; heapq.heappush(self.queue, (self.clock.now() + dt.timedelta(minutes=minutes), self.seq, kind, sid, kw))

    def record(self, sid, kind, outcome, **kw):
        row = {'day': self.day, 'at': self.clock.now().isoformat(timespec='seconds'), 'server': sid, 'group': self.servers[sid]['group'],
               'read': kind, 'outcome': outcome, 'registry_version': self.st(sid).get('registry_version')} | kw
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log, 'a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')
        write(self.out / 'state.json', self.state)

    def st(self, sid): return self.state['servers'].setdefault(sid, {'registry_version': self.servers[sid].get('registry_version')})

    def opted_out(self, s):
        host = (urllib.parse.urlsplit(s['url']).hostname or '').lower()
        return bool({s['id'].lower(), host} & {str(x).strip().lower() for x in self.cfg['opted_out']})

    def save_raw(self, pages):
        blob = json.dumps(pages).encode(); h = sha(blob); p = self.out / 'raw' / f'{h}.json.gz'
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True); t = p.with_name(h + '.tmp')
            t.write_bytes(gzip.compress(blob, mtime=0)); os.replace(t, p)
        return h

    def visit(self, kind, sid, was=None, new=None):
        s, st = self.servers[sid], self.st(sid); c = Client(s['url'], self.cfg); c.requests = 0
        try:
            check_url(s['url'], self.local); pages, info = c.fetch(st.get('era')); raw = self.save_raw(pages)
        except Stop as e:
            self.ended(kind, sid, e, c.requests); return
        except (RecursionError, ValueError, TypeError, KeyError, AttributeError) as e:   # a malformed reply must not end the day
            self.ended(kind, sid, Stop('bad_reply', error=type(e).__name__), c.requests); return
        fp = info['fp']; st.update(era=NEW if info['protocol'] == NEW else OLD, refused_reads=0)
        kw = info | {'raw': raw, 'requests': c.requests}
        if kind == 'second':
            verdict = ('steady' if fp == new else 'unstable') if new == was or was is None else \
                      'settled' if fp == new else 'flipped_back' if fp == was else 'unstable'
            st.update(last_fp=fp, last_day=self.day); self.record(sid, kind, 'listed', verdict=verdict, **kw); return
        was, gap = st.get('last_fp'), None
        if st.get('last_day'): gap = (dt.date.fromisoformat(self.day) - dt.date.fromisoformat(st['last_day'])).days
        changed = was is not None and fp != was
        control = (self.number + int(sha(sid)[:8], 16)) % self.cfg['control_every_reads'] == 0
        st.update(last_fp=fp, last_day=self.day, done=self.day)
        self.record(sid, kind, 'listed', changed=changed, days_since_last=gap, control=control and not changed, **kw)
        if changed or control: self.later(self.cfg['second_read_min'], 'second', sid, was=was, new=fp)

    def ended(self, kind, sid, e, requests):
        st, out = self.st(sid), e.outcome
        if out == 'retryable' and kind == 'first':
            self.record(sid, kind, out, requests=requests, will_retry=True, **e.info); self.later(self.cfg['retry_min'], 'retry', sid); return
        if out == 'refused' and kind != 'second':
            st['refused_reads'] = st.get('refused_reads', 0) + 1
            if st['refused_reads'] >= self.cfg['stop_after_refused_reads']: st['stopped'] = f'refused on {st["refused_reads"]} reads in a row'
        elif kind != 'second': st['refused_reads'] = 0
        if out == 'too_often':
            st['too_often'] = [d for d in st.get('too_often', []) if d != self.day] + [self.day]
            if len(st['too_often']) >= 2: st['stopped'] = 'asked us to slow down twice'
        if kind != 'second': st['done'] = self.day
        self.record(sid, kind, 'failed' if out == 'retryable' else out, requests=requests, stopped=st.get('stopped'), **e.info)

    def run(self):
        stamp = self.start.strftime('%Y-%m-%dT%H:%M:%SZ'); since = self.state['registry_since'] or self.cfg['registry_since']
        try:
            for n, v in self.registry(set(self.servers), since, self.cfg).items(): self.st(n)['registry_version'] = v
            self.state['registry_since'] = (self.start - dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ'); reg = 'ok'
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e: reg = 'failed: ' + type(e).__name__
        rng = random.Random(self.day)                                    # a different, repeatable order each time
        for sid in sorted(self.servers):
            st = self.st(sid)
            if self.opted_out(self.servers[sid]): st['stopped'] = 'owner opted out'
            if not st.get('stopped') and st.get('done') != self.day: self.later(rng.uniform(0, self.cfg['spread_min']), 'first', sid)
        end = self.start + dt.timedelta(minutes=self.cfg['max_run_min'])
        while self.queue:                                                # one connection at a time, over all servers
            t, _, kind, sid, kw = heapq.heappop(self.queue)
            if max(t, self.clock.now()) > end:
                if kind != 'second': self.st(sid)['done'] = self.day
                self.record(sid, kind, 'ran_out_of_time'); continue
            self.clock.wait_until(t); self.visit(kind, sid, **kw)
        return self.summary(stamp, reg)

    def summary(self, stamp, reg):
        rows = [json.loads(l) for l in open(self.log, encoding='utf-8')] if self.log.exists() else []
        final = {r['server']: r for r in rows if r['read'] != 'second' and not r.get('will_retry')}
        count = lambda k: {v: sum(r.get(k) == v for r in rows if r['read'] == 'second') for v in sorted({r[k] for r in rows if r.get(k)})}
        out = {}
        for r in final.values(): out[r['outcome']] = out.get(r['outcome'], 0) + 1
        bad = sum(v for k, v in out.items() if k in ('failed', 'ran_out_of_time'))
        s = {'day': self.day, 'started': stamp, 'ended': self.clock.now().strftime('%Y-%m-%dT%H:%M:%SZ'), 'registry': reg, 'servers_visited': len(final),
             'outcomes': out, 'changed': sum(bool(r.get('changed')) for r in final.values()), 'second_reads': count('verdict'),
             'requests': sum(r.get('requests', 0) for r in rows), 'stopped': {k: v['stopped'] for k, v in self.state['servers'].items() if v.get('stopped')},
             'our_outage': bool(final) and bad > self.cfg['outage_share'] * len(final)}
        write(self.out / 'state.json', self.state); write(self.out / 'days' / f'{self.day}.json', s); return s


def problems(cfg, servers, today):
    """Everything that still blocks a live run, in plain words."""
    p = [f'owner decision missing: {k}' for k in OWNER if cfg.get(k) in (None, '', False)]
    w = cfg.get('identify_as')
    if w and w != 'generic' and not str(w).startswith('https://'): p.append('identify_as must be "generic" or an https address')
    try:
        if not dt.date.fromisoformat(cfg['first_day']) <= today <= dt.date.fromisoformat(cfg['last_day']) + dt.timedelta(days=cfg['late_days']): p.append('today is outside the capture window')
    except (TypeError, ValueError): p.append('capture dates are not set')
    if not cfg.get('registry_since'): p.append('registry_since is not set (use the freeze time)')
    if w and w != 'generic' and not cfg.get('identify_page_is_public'): p.append('the public page that requests link to is not up yet')
    if servers and cfg.get('servers_sha256') != sha(canon(servers)): p.append('the server list is not frozen, or changed after the freeze')
    if not servers: p.append('servers.json is empty: the sample has not been picked')
    hosts = [urllib.parse.urlsplit(s['url']).hostname for s in servers]
    if len(set(hosts)) != len(hosts): p.append('two servers share a web host')
    p += [f"not an https address: {s['id']}" for s in servers if not s['url'].startswith('https://')]
    return p


def main():
    a = argparse.ArgumentParser(); a.add_argument('do', choices=['check', 'run']); a.add_argument('--settings', required=True)
    a.add_argument('--servers', required=True); a.add_argument('--out'); a.add_argument('--live', action='store_true'); a = a.parse_args()
    if a.out and '_work' not in Path(a.out).resolve().parts: raise SystemExit('--out must be inside _work, which git ignores: this repository is public')
    cfg = settings(a.settings, a.servers); servers = json.loads(Path(a.servers).read_text()) if Path(a.servers).exists() else []
    p = problems(cfg, servers, dt.datetime.now(dt.timezone.utc).date())
    if a.do == 'check' or p or not a.live or not a.out:
        if a.do == 'run' and not a.live: p.append('--live was not given')
        if a.do == 'run' and not a.out: p.append('--out was not given')
        print('Ready for a live run.' if not p else 'Not ready for a live run:\n- ' + '\n- '.join(p)); sys.exit(bool(p))
    if due(cfg, dt.datetime.now(dt.timezone.utc).date()) is None: print('No read is due today. Nothing was contacted.'); return
    print(json.dumps(Day(cfg, servers, a.out).run(), indent=1))


if __name__ == '__main__': main()
