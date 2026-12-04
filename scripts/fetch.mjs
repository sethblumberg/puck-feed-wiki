import fs from 'node:fs';
import WebSocket from 'ws';
import { nip19 } from 'nostr-tools';
// Public key of the Puck feed (public info). Override with FEED_NPUB.
const npub = process.env.FEED_NPUB || 'npub1vepwy6rm9rtfte8l0el298j4h97dyz230d477s7a5cj6va6y43qqgenwft';
const k = { npub, pubkeyHex: nip19.decode(npub).data };
const cfg = { relays: ['wss://relay.primal.net', 'wss://nos.lol', 'wss://relay.damus.io'] };
function query(url, filter, timeoutMs = 10000) {
  return new Promise((resolve) => {
    const events = [], sub = 'q' + Math.random().toString(36).slice(2, 8), ws = new WebSocket(url);
    const finish = () => { clearTimeout(t); try { ws.close(); } catch {} resolve(events); };
    const t = setTimeout(finish, timeoutMs);
    ws.on('open', () => ws.send(JSON.stringify(['REQ', sub, filter])));
    ws.on('message', (data) => { let m; try { m = JSON.parse(data.toString()); } catch { return; }
      if (m[0] === 'EVENT' && m[1] === sub) events.push(m[2]); if (m[0] === 'EOSE' && m[1] === sub) finish(); });
    ws.on('error', finish);
  });
}
const all = new Map();
for (const url of cfg.relays) {
  for (const kinds of [[0],[1],[30023]]) {
    let until = Math.floor(Date.now()/1000)+60;
    for (let page=0; page<20; page++) {
      const evs = await query(url, { authors:[k.pubkeyHex], kinds, limit:500, until }, 15000);
      let n=0; for (const e of evs) { if(!all.has(e.id)){all.set(e.id,e);n++;} }
      console.error(url, kinds, 'page', page, evs.length, 'new', n);
      if (evs.length < 2) break;
      const min = Math.min(...evs.map(e=>e.created_at));
      if (min >= until) break; until = min - 1;
      if (evs.length < 400) break;
    }
  }
}
fs.writeFileSync(process.argv[2], JSON.stringify({pubkey:k.pubkeyHex, npub:k.npub, events:[...all.values()]}, null, 1));
console.error('total', all.size);
