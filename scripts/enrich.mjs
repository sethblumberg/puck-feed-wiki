import fs from 'node:fs';
import { nip19 } from 'nostr-tools';
const d = JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
for (const e of d.events) {
  if (e.kind===1) e.nevent = nip19.neventEncode({id:e.id, relays:['wss://relay.primal.net'], author:e.pubkey});
  if (e.kind===30023) { const dt=e.tags.find(t=>t[0]==='d')[1]; e.naddr = nip19.naddrEncode({kind:30023,pubkey:e.pubkey,identifier:dt,relays:['wss://relay.primal.net']}); }
  if (e.kind===1) { e.naddr_refs = [...e.content.matchAll(/naddr1[0-9a-z]+/g)].map(m=>{try{return nip19.decode(m[0]).data.identifier}catch{return null}}).filter(Boolean); e.naddr_raw=[...e.content.matchAll(/naddr1[0-9a-z]+/g)].map(m=>m[0]); }
}
fs.writeFileSync(process.argv[3], JSON.stringify(d,null,1));
const refs = {};
for (const e of d.events) for (const m of e.content.matchAll(/(?:nostr:)?(nevent1|naddr1|note1)[0-9a-z]+/g)) {
  const s = m[0].replace(/^nostr:/,'');
  try { const x = nip19.decode(s); refs[s] = x.type==='naddr' ? {d:x.data.identifier} : x.type==='note' ? {id:x.data} : {id:x.data.id}; } catch {}
}
fs.writeFileSync(process.argv[3].replace('.json','-refs.json'), JSON.stringify(refs,null,1));
