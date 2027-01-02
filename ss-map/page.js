(() => {
  'use strict';
  const M = SS.map, R = SS.rooms, $ = (q) => document.querySelector(q);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const VERDICT = { reach: ['Reachable', 'You can get this now.'], tricky: ['Tricky', 'Needs precise movement or an easy skip.'], after: ['After another pickup', ''],
    accept: ['Accept the wish first', 'Nothing to get there before you accept the wish. The route goes to where it is given.'],
    wish: ['Wish reward', 'Given for finishing a wish, not picked up here. The route goes to where it is handed over.'], noroute: ['No route known', 'The pin is where the game puts it, but the route checker has no Sea of Sorrow rooms: it can\'t say how to get there, or whether you can yet.'], blocked: ['Blocked', ''], taken: ['Taken', ''] };
  const small = matchMedia('(max-width: 760px)'), upright = matchMedia('(orientation: portrait)'), sheeted = () => document.body.classList.contains('sheet');   // sheeted: the list is a sheet at the bottom, see layout()
  const pt = (x, y) => L.latLng(-y, x);

  /* ── The map: the game's own pieces, drawn tile by tile from the atlas ── */
  const map = L.map('map', { crs: L.CRS.Simple, zoomSnap: 0.1, zoomDelta: 0.5, wheelPxPerZoomLevel: 110, minZoom: -3, maxZoom: 4, attributionControl: false, zoomControl: false });
  const view = R.mapView({ ...D.game, mapVars: D.game.pd }, { all: true });
  // Sea of Sorrow's islands: the game never shows two at once, so their place beside Pharloom is the data set's. Only once the save has been there.
  view.pieces = view.pieces.filter((p) => !p.faint || !M.ZONES[p.e.a].name);
  const sheet = new Image();
  const Pieces = L.GridLayer.extend({
    createTile(c, done) {
      const size = this.getTileSize().x, dpr = Math.min(2, devicePixelRatio || 1), s = 2 ** c.z, t = document.createElement('canvas');
      t.width = t.height = size * dpr;
      sheet.decode().then(() => {
        const put = (ctx, list) => {
          for (const p of list) {
            const [x, y, w, h, sx, sy] = M.CELLS[p.cell], X = x * s - c.x * size, Y = y * s - c.y * size;
            if (X < size && Y < size && X + w * s > 0 && Y + h * s > 0) ctx.drawImage(sheet, sx * 2, sy * 2, w * 2, h * 2, X * dpr, Y * dpr, w * s * dpr, h * s * dpr);
          }
        };
        const ctx = t.getContext('2d'); ctx.imageSmoothingQuality = 'high';
        this.options.paint(ctx, put, () => { const o = document.createElement('canvas'); o.width = o.height = size * dpr; const k = o.getContext('2d'); k.imageSmoothingQuality = 'high'; return k; });
        done(null, t);
      });
      return t;
    },
  });
  const opts = { tileSize: 512, minZoom: -3, maxZoom: 4, noWrap: true, keepBuffer: 1, updateWhenZooming: false };
  let showAll = true, routeRooms = new Set();
  for (const [p, z] of [['baseroom', 200], ['routeroom', 210], ['area', 450], ['line', 460]]) map.createPane(p).style.zIndex = z;
  map.getPane('area').style.pointerEvents = 'none';
  const base = new Pieces({ ...opts, pane: 'baseroom', paint(ctx, put, spare) {
    if (showAll) { const o = spare(); put(o, view.pieces.filter((p) => p.faint)); ctx.globalAlpha = 0.34; ctx.drawImage(o.canvas, 0, 0); ctx.globalAlpha = 1; }   // faded as one, so overlaps aren't twice as strong
    put(ctx, view.pieces.filter((p) => !p.faint));
  } }).addTo(map);
  const lit = new Pieces({ ...opts, pane: 'routeroom', paint(ctx, put) {
    put(ctx, view.pieces.filter((p) => routeRooms.has(R.roomPiece(p.e.s).toLowerCase())));
    ctx.globalCompositeOperation = 'source-atop'; ctx.fillStyle = 'rgba(255, 236, 214, .2)'; ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  } });
  sheet.src = D.sheet;

  const names = Object.entries(D.labels).map(([name, [x, y]]) => { const e = el('div', 'area', name); L.marker(pt(x, y), { pane: 'area', interactive: false, icon: L.divIcon({ className: '', html: e, iconSize: [0, 0] }) }).addTo(map); return { e, x, y }; });
  function placeNames() {   // moved up or down off the pins and each other; left out where nothing is free
    const taken = [...document.querySelectorAll('.pin, .here, .caravan')].map((e) => e.getBoundingClientRect());
    for (const n of [...tags, ...names]) { n.e.style.visibility = ''; n.e.style.marginTop = 0; }
    for (const n of [...tags, ...names]) {
      const r = n.e.getBoundingClientRect();
      const dy = [0, -14, 14, -28, 28, -42, 42].find((d) => Math.abs(d) <= 86 * 2 ** map.getZoom() && !taken.some((t) => r.left < t.right + 4 && r.right > t.left - 4 && r.top + d < t.bottom && r.bottom + d > t.top));
      if (dy === undefined) { n.e.style.visibility = 'hidden'; continue; }
      n.e.style.marginTop = dy + 'px'; taken.push({ left: r.left, right: r.right, top: r.top + dy, bottom: r.bottom + dy });
    }
  }
  const spots = L.layerGroup(D.pins.map(([k, x, y]) => L.marker(pt(x, y), { zIndexOffset: -500, icon: L.divIcon({ className: 'spot', iconSize: [22, 22], html: `<img alt="" src="${D.icons[k]}">` }) }).bindTooltip({ bench: 'Bench', bellway: 'Bellway', ventrica: 'Ventrica' }[k])));
  const caravan = D.caravan && L.marker(pt(...D.caravan.at), { zIndexOffset: 500, riseOnHover: true, keyboard: false, icon: L.divIcon({ className: '', iconSize: [48, 48], iconAnchor: [24, 80], html: `<div class="caravan"><img alt="Flea Caravan" src="${D.icons.caravan}"></div>` }) })
    .bindTooltip(`<b>Flea Caravan</b><span>Now at ${D.caravan.area}</span>`, { direction: 'top', offset: [0, -80] }).addTo(map);   // held above its place, clear of the pins there
  const bench = D.save.bench;
  if (bench.at) L.marker(pt(bench.at[0], bench.at[1]), { interactive: false, zIndexOffset: 1000, icon: L.divIcon({ className: '', iconSize: [0, 0], html: `<div class="here">${small.matches ? 'Bench' : 'Your last bench'}</div>` }) }).addTo(map);

  /* ── Pins ── */
  const on = { v: new Set(['reach', 'tricky', 'after', 'accept', 'wish', 'noroute', 'blocked']), k: new Set(D.kinds.filter((k) => k[2]).map((k) => k[0])) };
  const iconOf = (i) => (i.prey && D.icons[`journal:${i.prey[0][0]}`]) || D.icons[i.icon] || D.icons[i.n] || D.icons[D.kinds.find((k) => k[0] === i.k)[1]];
  const PLACE = { room: 'Only the room is known, so the pin is in its middle.', off: 'The game has it outside the shape the map draws for its room, so this spot is approximate.', door: 'It is inside a room the map doesn\'t draw, so the pin is at that room\'s door.' };
  const pins = L.layerGroup().addTo(map);
  let query = '', picked = null, wish = null, who = null, tab = 'items', tags = [];   // wish, who: the wish or person the map is kept to
  const fmt = (n) => n.toLocaleString('en');
  function price(s) {   // what a ware costs, each currency with its icon
    const e = el('span', 'price');
    for (const [k, n, name] of [['rosaries', s.price, 'rosaries'], ['craftmetal', s.craftmetal, 'Craftmetal'], ['oil', s.oil, 'Pale Oil']]) if (n) {
      const c = el('span', '', fmt(n)), img = el('img'); img.src = D.icons[k]; img.alt = name; img.title = name; c.append(img); e.append(c);
    }
    if (!e.children.length) e.append(el('span', '', 'Free'));
    return e;
  }
  function trader(i) {   // the shopkeeper, the price, and the rest of the stock
    const s = i.shop, box = el('section', 'shop'), top = el('div', 'keeper'), who = el('div'), art = el('img', D.traders[s.by] ? '' : 'none'), have = D.save.rosaries, short = s.price - have;
    art.src = D.traders[s.by] || D.icons.trader; art.alt = '';
    who.append(el('small', '', 'Sold by'), el('b', '', s.name), price(s));
    if (i.c !== 'taken' && s.price) who.append(el('small', short > 0 ? 'short' : 'enough', short > 0 ? `You carry ${fmt(have)}, ${fmt(short)} short` : `You carry ${fmt(have)}, enough`));
    top.append(art, who); box.append(top);
    const rest = D.items.filter((o) => o !== i && o.shop && o.shop.by === s.by).sort((a, b) => (a.c === 'taken') - (b.c === 'taken') || a.shop.price - b.shop.price);
    if (rest.length) {
      const list = el('div', 'stock'); box.append(el('h3', '', `Also from ${s.name}`), list);
      for (const o of rest) {
        const r = el('button', `ware${o.c === 'taken' ? ' got' : ''}`), img = el('img'); img.src = iconOf(o); img.alt = '';
        r.append(img, el('span', '', o.item), o.c === 'taken' ? el('small', '', 'Got it') : price(o.shop)); r.onclick = () => pick(o); list.append(r);
      }
    }
    return box;
  }
  for (const i of D.items) for (const l of i.route ? i.route.legs : []) for (const s of l.steps) s.uses = (s.uses || []).map((n) => D.uses[n]);
  const entryOf = (i) => i.k === 'Hunt' ? i.prey.map(([n]) => D.journal.find((e) => e.name === n)) : D.journal.filter((e) => !e.full && i.n === `Boss: ${e.name}`);   // what it gives the Hunter's Journal
  const wishOf = (i) => (i.for || []).map((n) => D.wishes.find((w) => w.name === n)).filter(Boolean);
  const wishIcon = (w) => { const e = el('img'); e.src = D.icons[w.icon] || D.icons.Wish; e.alt = ''; return e; };   // as in the game's quest log
  const STANDS = { open: 'Accepted', offered: 'You can accept it now', later: 'Not on offer yet', done: 'Finished' };
  const far = (i) => i.route ? i.route.legs.reduce((a, l) => a + l.steps.length, 0) : 0;
  const steps = (i) => { const n = far(i); return n ? `${n} step${n > 1 ? 's' : ''}` : ''; };
  const said = (i) => i.c === 'after' || i.c === 'blocked' ? i.v[0] + i.v.slice(1).replace(/^(FTER|LOCKED: )/, (m) => m === 'FTER' ? 'fter' : 'locked: ') : VERDICT[i.c][0];
  for (const w of D.wishes) {   // todo: what is left, the way to go about it; rest: had, or not needed any more; num: which to get first
    const ends = ['Accept', 'Hand in'].map((e) => D.items.find((i) => i.n === `${e}: ${w.name}`)).filter(Boolean), order = Object.keys(VERDICT), rank = (i) => Math.max(1, order.indexOf(i.c));   // reachable and tricky count alike
    const placed = (p) => ({ had: p.had, i: D.items.find((i) => i.n === p.n) || { ...p, k: 'Quest item', bare: true, c: p.had || w.state === 'done' ? 'taken' : 'blocked', v: p.had ? 'Got it' : w.why ? `Waits for ${w.why}` : 'Not needed any more' } }), all = w.parts.map(placed), near = (a, b) => rank(a) - rank(b) || far(a) - far(b);
    w.first = w.first.map(placed); w.before = w.first.filter((p) => !p.had).map((p) => p.i).sort(near);   // before: still to do to get it offered
    const left = (p) => !p.had && w.n < w.of && w.state !== 'done';
    const todo = all.filter(left).map((p) => p.i); if (!w.order) todo.sort(near);
    w.todo = [...ends, ...todo]; w.rest = all.filter((p) => !left(p)); w.all = [...w.first.map((p) => p.i), ...w.todo, ...w.rest.map((p) => p.i)];
    w.num = new Map([...w.before, ...w.todo].filter((i) => far(i) && i.c !== 'accept').map((i, n) => [i, n + 1]));
  }
  const people = D.vendors.map((v) => ({ ...v, wares: D.items.filter((i) => i.shop && i.shop.by === v.by), wishes: [] }));
  for (const w of D.wishes) if (w.giver) {   // 'the couriers Tipp and Pill in Bellhart': who, and where
    const [, n, area] = /^(?:the )?(.*?)(?:,? (?:in|at|on|when called to) (?:the )?(.*))?$/.exec(w.giver), name = n[0].toUpperCase() + n.slice(1);
    let p = people.find((q) => q.name === name || (q.by && name.includes(q.name)));
    if (!p) people.push(p = { name, at: w.giverAt, area, wares: [], wishes: [] });
    p.name = name; p.giver = w.giver; p.wishes.push(w);   // a shopkeeper with wishes is one person
  }
  if (D.prince) people.push({ ...D.prince, wares: [], wishes: [] });   // nothing to sell or ask: `says` is what there is to know
  for (const p of people) { const n = (s) => p.wishes.filter((w) => w.state === s).length; p.left = p.wares.filter((i) => i.c !== 'taken'); p.does = [[p.left.length, 'to buy'], [n('offered'), 'on offer'], [n('open'), 'accepted'], [n('later'), 'not on offer yet']].filter(([k]) => k); }
  const endOf = (i) => (/^(Accept|Hand in): /.exec(i.n) || [])[1];
  const keeperOf = (i) => {   // who sells it, or gives or takes the wish: they get the pin, not each thing they have
    if (i.shop) return people.find((p) => p.by === i.shop.by);
    const w = endOf(i) && D.wishes.find((o) => i.n === `${endOf(i)}: ${o.name}`), by = w && (endOf(i) === 'Accept' ? w.giver : w.hand); return by && people.find((p) => p.giver === by);
  };
  const bar = (w) => { if (!w.of) return ''; const e = el('span', 'count', `${w.n} of ${w.of}`), b = el('i'); b.style.setProperty('--p', `${100 * w.n / w.of}%`); e.append(b); return e; };
  function wishRow(w, from = null) {   // one line of the log; on an item's page it leads to the wish
    const b = el('button', `row wish w-${w.state}${w === wish ? ' on' : ''}`), t = el('span', '', w.name), next = [...w.num.keys()][0], a = (s) => s && t.append(el('small', '', s));
    if (w.story) a('Main story');
    if (w.state === 'offered') a(`From ${w.giver}`); else if (w.state === 'later') a(`Waits for ${w.why}`); else if (w.state === 'done') a(w.reward && `Reward: ${w.reward}`); else if (!next) a(w.todo.some((i) => i.c === 'noroute') ? 'On the map, no route known' : w.note || 'Nothing to reach for it yet');
    if (next && w.state !== 'offered') a(`${w.state === 'later' && !w.before.includes(next) ? 'You can already get' : 'Next'}: ${endOf(next) ? `hand it in to ${w.hand}` : next.n}, ${steps(next)}`);
    b.append(el('i', 'g'), wishIcon(w), t, bar(w)); b.onclick = () => show(w === wish && !picked ? null : w, null, true, from); return b;
  }
  function personRow(p) {
    const b = el('button', `row${p === who ? ' on' : ''}${p.does.length || p.more || p.says ? '' : ' idle'}`), img = el('img'), t = el('span', '', p.name); img.src = face(p); img.alt = ''; b.dataset.n = p.name;
    t.append(el('small', '', [p.area, p.does.map(([n, s]) => `${n} ${s}`).join(', ') || p.says || (p.more ? 'the save can\'t say what is left' : 'nothing left')].filter(Boolean).join(': ')));
    b.append(img, t); b.onclick = () => show(null, null, true, p === who && !wish && !picked ? null : p); return b;
  }
  const face = (p) => D.traders[p.by || p.id] || D.givers[p.giver] || (p.by || p.says ? D.icons.trader : wishIcon(p.wishes.find((w) => w.state !== 'done') || p.wishes[0]).src);
  function toPerson(box) { const b = el('button', 'back to', `\u2039 ${who.name}`); b.setAttribute('aria-label', `Back to ${who.name}`); b.onclick = () => show(null, null, true, who); box.append(b); }
  function personPage(box, p) {
    const close = el('button', 'back close', 'Close'), top = el('div', 'keeper'), t = el('div'), art = el('img', D.traders[p.by || p.id] || D.givers[p.giver] ? '' : 'none'), card = el('section', 'shop'); close.onclick = () => show(null, null);
    art.src = face(p); art.alt = ''; t.append(el('small', '', p.by ? p.wishes.length ? 'Shop and wishes' : 'Shop' : p.says ? 'Now in' : 'Wishes')); if (p.area) t.append(el('b', '', p.area)); top.append(art, t); card.append(top);
    const ware = (i) => {
      const r = el('button', `ware${i.c === 'taken' ? ' got' : ''}`), img = el('img'), n = el('span', '', i.item); img.src = iconOf(i); img.alt = ''; if (i.c !== 'taken') n.append(el('small', '', said(i)));
      r.append(img, n, i.c === 'taken' ? el('small', '', 'Got it') : price(i.shop)); r.onclick = () => show(null, i, true, p); return r;
    };
    if (p.by) {
      const stock = el('div', 'stock'); stock.append(...p.left.map(ware), ...p.wares.filter((i) => i.c === 'taken').map(ware), ...(p.more || []).map((m) => { const r = el('div', 'ware'), img = el('img'); img.src = D.icons.trader; img.alt = ''; r.append(img, el('span', '', m.item), price(m)); return r; }));
      card.append(el('h3', '', `For sale, you carry ${fmt(D.save.rosaries)} rosaries`), stock);
    }
    box.append(close, el('h2', '', p.name), card); if (p.says) box.append(el('p', '', p.says));
    for (const [s, title] of [['offered', 'You can accept now'], ['open', 'Accepted'], ['later', 'Not on offer yet'], ['done', 'Finished']]) { const l = p.wishes.filter((w) => w.state === s); if (l.length) box.append(el('h3', '', title), ...l.map((w) => wishRow(w, p))); }
    if (p.by) box.append(el('p', 'note', 'Area maps, map pins, furnishings, shard pouches and rosary strings aren\'t listed.'));
    if (p.more) box.append(el('p', 'note warn', 'The map can\'t tell which of these you have bought.'));
    if (p.moves) box.append(el('p', 'note', 'Turns up in more than one place, so may not be at the pin.'));
    if (!p.at) box.append(el('p', 'note warn', 'The place is unknown, so it has no pin.')); else if (PLACE[p.at[2]]) box.append(el('p', 'note warn', PLACE[p.at[2]]));
    box.append(fix); box.scrollTop = 0;
  }
  function wishPage(box, w) {
    const close = el('button', 'back close', 'Close'), v = el('div', `verdict w-${w.state}`); close.onclick = () => show(null, null);
    v.append(el('i', 'g'), el('span', '', STANDS[w.state]), bar(w)); box.append(close); if (who) toPerson(box); const name = el('h2', 'named', w.name); name.prepend(wishIcon(w)); box.append(name, v, el('p', '', w.asks));
    if (w.why) box.append(el('p', 'note warn', `Waits for ${w.why}.`));
    const part = (i, had) => {
      const r = el('button', `part c-${i.c}`), img = el('img'), t = el('span', '', { Accept: `Accept it from ${w.giver}`, 'Hand in': `Hand it in to ${w.hand}` }[endOf(i)] || i.n), n = w.num.get(i), out = w.rest.some((p) => p.i === i);
      img.src = iconOf(i); img.alt = ''; const state = el('small'); state.append(el('i', 'g'), [had ? 'Got it' : out ? 'Not needed now' : w.state === 'later' && i.c === 'blocked' ? 'Not yet' : said(i), i.area, out || i.c === 'accept' ? '' : steps(i), i.sure === false && !out ? 'maybe taken' : ''].filter(Boolean).join(', ')); t.append(state);
      r.append(el('b', n ? 'num' : 'num no', n || (had ? '\u2713' : '\u2013')), img, t); r.disabled = i.bare && !i.at;
      r.onclick = () => i.bare ? map.setView(pt(i.at[0], i.at[1]), Math.max(map.getZoom(), 1.5), { animate: false }) : pick(i); return r;
    };
    if (w.first.length) box.append(el('h3', '', 'To get it offered'), el('p', 'note', w.how), ...w.before.map((i) => part(i)), ...w.first.filter((p) => p.had).map((p) => part(p.i, true)));
    if (w.todo.length) {
      const some = w.todo.filter((i) => !endOf(i)).length, need = w.of - w.n;
      box.append(el('h3', '', w.state === 'later' ? 'What it will ask' : 'Still to do'));
      if (w.todo.filter((i) => w.num.has(i)).length > 1) box.append(el('p', 'note', `${w.state === 'offered' ? 'Accept it, then n' : 'N'}earest to your last bench first.`));
      if (some > need) box.append(el('p', 'note', `Any ${need} of these ${some} will do.`));
      box.append(...w.todo.map((i) => part(i)));
    }
    if (w.rest.length) box.append(el('h3', '', w.state === 'done' ? 'What it asked' : w.rest.every((p) => p.had) ? 'Got it' : 'Had or not needed'), ...w.rest.map((p) => part(p.i, p.had)));
    const facts = el('dl');
    for (const [k, t] of [['Accept', w.giver && `From ${w.giver}`], ['Hand in', w.hand && `To ${w.hand}`], ['Reward', w.reward]]) if (t) facts.append(el('dt', '', k), el('dd', '', t));
    box.append(facts); if (w.note) box.append(el('p', 'note', w.note));
    box.append(el('p', 'note', w.all.some((i) => i.at) ? 'The map shows only this wish until you close it.' : 'It has no parts to show on the map.'));
    if (w.all.some((i) => i.at)) { const b = el('button', 'back wide', 'Show all of it on the map'); b.onclick = () => frame(w); box.append(b); }
    box.append(fix); box.scrollTop = 0;
  }
  const marksOf = (w) => [['Accept here', w.giverAt, w.state === 'later'], ['Hand in here', w.handAt, w.state === 'open' && w.n < w.of]].filter(([, at, now]) => at && now);
  const go = (p) => { if (p.at) fit(L.latLngBounds([pt(p.at[0], p.at[1])]), 1.5); };
  const frame = (w) => { const at = [...w.all.map((i) => i.at), ...marksOf(w).map((m) => m[1])].filter(Boolean); if (at.length) fit(L.latLngBounds(at.map((p) => pt(p[0], p[1]))), 1.5); };
  const hit = (i) => [i.n, i.for ? `${i.for.join(' ')} quest wish` : '', i.k, i.area, i.scene, i.req, ...(i.prey || []).map((p) => p[0])].join(' ').toLowerCase().includes(query);
  const listed = () => D.items.filter((i) => i === picked || (on.v.has(i.c) && (query ? hit(i) : on.k.has(i.k))));
  const shown = () => wish ? wish.all : who && !picked ? D.items.filter((i) => i.c !== 'taken' && keeperOf(i) === who) : listed();
  function stops() {   // what gets a pin: {at, i: an item} or {at, p: a person, has: their items}. A wish's own map keeps its parts apart
    const all = [];
    for (const i of shown()) if (i.at) {
      const p = wish ? null : keeperOf(i), s = p && all.find((o) => o.p === p && o.at[0] === i.at[0] && o.at[1] === i.at[1]);
      if (s) s.has.push(i); else all.push(p ? { at: i.at, p, has: [i] } : { at: i.at, i });
    }
    for (const p of people) if (p.says && !wish && (who && !picked ? p === who : query ? personHit(p) : on.v.size && D.kinds.every((k) => !k[2] || on.k.has(k[0])))) all.push({ at: p.at, p, has: [] });   // filters narrowed to some kinds leave him out
    if (who && !wish && !picked && who.at && !all.length) all.push({ at: who.at, p: who, has: [] });
    return all;
  }
  function personPin({ at, p, has }) {   // → its element and tooltip
    const order = Object.keys(VERDICT), best = has.map((i) => i.c).sort((a, b) => order.indexOf(a) - order.indexOf(b))[0] || (p.says ? '' : 'blocked'), MOST = 8;
    const d = el('div', `pin face${best && ` c-${best}`}${at[2] === 'exact' ? '' : ' approx'}${p === who || has.includes(picked) ? ' on' : ''}`), img = el('img'), tip = el('div'); img.alt = ''; img.src = face(p);
    d.append(img); if (best) d.append(el('i', 'g')); if (has.length > 1) d.append(el('b', 'many', has.length));
    tip.append(el('b', '', p.name)); if (p.says) tip.append(el('span', '', `${p.area}: ${p.says}`)); for (const i of has.slice(0, MOST)) { const r = el('div', '', i.shop ? i.item : i.n); if (i.shop && i.c !== 'taken') r.append(' ', price(i.shop)); tip.append(r); }
    if (has.length > MOST) tip.append(el('span', '', `and ${has.length - MOST} more`));
    d.who = p; d.open = () => show(null, null, true, p); return [d, tip];
  }
  let size = 36;
  function drawPins() {
    pins.clearLayers(); tags = [];
    size = Math.round(Math.max(18, Math.min(small.matches ? 30 : 36, 36 + 9 * (map.getZoom() + .6)))); if (wish) size = Math.max(size, 30);   // smaller as the map gets smaller, but a wish has few
    const groups = [], gap = size + 2;
    for (const s of stops()) {
      const g = groups.find((o) => Math.hypot(o[0].at[0] - s.at[0], o[0].at[1] - s.at[1]) < 5);
      if (g) g.push(s); else groups.push([s]);
    }
    for (const g of groups) g.forEach((s, n) => {
      const i = s.i, off = (n - (g.length - 1) / 2) * gap;
      if (s.p) {
        const [d, tip] = personPin(s); d.style.setProperty('--s', size + 'px');
        L.marker(pt(s.at[0], s.at[1]), { riseOnHover: true, zIndexOffset: d.classList.contains('on') ? 900 : 100, keyboard: false, icon: L.divIcon({ className: '', html: d, iconSize: [size, size], iconAnchor: [size / 2 - off, size / 2] }) })
          .bindTooltip(tip, { direction: 'top', offset: [off, -18] }).on('click', d.open).addTo(pins); return;
      }
      const d = el('div', `pin c-${i.c}${i.at[2] === 'exact' ? '' : ' approx'}${i === picked ? ' on' : ''}`);
      d.style.setProperty('--s', size + 'px'); d.item = i; if (!i.bare) d.open = () => pick(i);
      if (D.icons[i.icon]) d.classList.add('log');
      d.innerHTML = `<img alt="" src="${iconOf(i)}"><i class="g"></i>`;
      if (wish && !picked) { const e = el('span', 'tag', (i.c === 'taken' ? '\u2713 ' : '') + (endOf(i) || i.n)), n = wish.num.get(i); if (n) d.append(el('b', 'num', n)); if (!/#\d+$/.test(i.n)) { d.append(e); tags.push({ e }); } }   // a numbered name says nothing the pin doesn't
      const tip = el('div'); tip.append(el('b', '', i.n), el('span', '', i.v)); if (i.for) tip.append(el('span', 'for', `For ${i.for.join(', ')}`)); if (i.shop) tip.append(price(i.shop));
      L.marker(pt(i.at[0], i.at[1]), { riseOnHover: true, zIndexOffset: i === picked ? 900 : i.c === 'blocked' ? -100 : 0, keyboard: false,
        icon: L.divIcon({ className: '', html: d, iconSize: [size, size], iconAnchor: [size / 2 - off, size / 2] }) })
        .bindTooltip(tip, { direction: 'top', offset: [off, -18] }).on('click', () => { if (d.open) d.open(); }).addTo(pins);
    });
    if (wish && !picked) for (const [text, at] of marksOf(wish)) L.marker(pt(at[0], at[1]), { interactive: false, zIndexOffset: 800, icon: L.divIcon({ className: '', iconSize: [0, 0], html: `<div class="here end">${text}</div>` }) }).addTo(pins);
    if (who && !wish && !picked && who.at) L.marker(pt(who.at[0], who.at[1]), { interactive: false, zIndexOffset: 800, icon: L.divIcon({ className: '', iconSize: [0, 0], html: el('div', 'here end over', who.name) }) }).addTo(pins);
    placeNames();
  }

  /* ── The route. A room's inside: the shortest way through its shape on the map, kept off the walls.
        It says which rooms and doors, not the jumps, so it is always dashed. ── */
  const masks = {};
  function maskOf(scene) {
    const m = D.masks[(scene || '').toLowerCase()];
    if (!m) return null;
    if (masks[scene]) return masks[scene];
    const [x, y, w, h, b] = m, raw = atob(b), row = (w + 7) >> 3, n = w * h, far = new Int16Array(n).fill(-1), q = [];
    const open = (i, j) => i >= 0 && j >= 0 && i < w && j < h && (raw.charCodeAt(j * row + (i >> 3)) >> (7 - (i & 7))) & 1;
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) if (!open(i, j)) { far[j * w + i] = 0; } else if (!open(i - 1, j) || !open(i + 1, j) || !open(i, j - 1) || !open(i, j + 1)) { far[j * w + i] = 1; q.push(j * w + i); }
    for (let k = 0; k < q.length; k++) { const c = q[k], i = c % w, j = (c - i) / w; for (const [a, d] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const t = (j + d) * w + i + a; if (open(i + a, j + d) && far[t] < 0) { far[t] = far[c] + 1; q.push(t); } } }
    return (masks[scene] = { x, y, w, h, far });
  }
  function inside(scene, a, b) {   // → points, or null when the shape doesn't join them
    const m = maskOf(scene);
    if (!m) return null;
    const { w, h, far } = m;
    const snap = (p) => { let best = -1, bd = 12 * 12; for (let k = 0; k < far.length; k++) if (far[k] > 0) { const dx = m.x + (k % w) + .5 - p[0], dy = m.y + Math.floor(k / w) + .5 - p[1], d = dx * dx + dy * dy; if (d < bd) { bd = d; best = k; } } return best; };
    const s = snap(a), e = snap(b);
    if (s < 0 || e < 0) return null;
    const cost = new Float64Array(w * h).fill(Infinity), prev = new Int32Array(w * h).fill(-1), buckets = [[s]];
    cost[s] = 0;
    for (let lvl = 0; lvl < buckets.length; lvl++) for (const c of buckets[lvl] || []) {   // Dijkstra in tenths
      if (Math.round(cost[c] * 10) !== lvl) continue;
      if (c === e) { lvl = buckets.length; break; }
      const i = c % w, j = (c - i) / w;
      for (let dj = -1; dj < 2; dj++) for (let di = -1; di < 2; di++) {
        const x = i + di, y = j + dj, t = y * w + x;
        if ((!di && !dj) || x < 0 || y < 0 || x >= w || y >= h || far[t] <= 0) continue;
        const v = Math.round((cost[c] + Math.hypot(di, dj) * (1 + 6 / (far[t] * far[t]))) * 10) / 10;
        if (v < cost[t]) { cost[t] = v; prev[t] = c; const k = Math.round(v * 10); (buckets[k] = buckets[k] || []).push(t); }
      }
    }
    if (cost[e] === Infinity) return null;
    let p = []; for (let c = e; c >= 0; c = prev[c]) p.unshift([m.x + (c % w) + .5, m.y + Math.floor(c / w) + .5]);
    p = [a, ...p.filter((_, k) => k % 3 === 1), b];
    for (let r = 0; r < 2; r++) p = p.flatMap((q, k) => k === 0 || k === p.length - 1 ? [q] : [[(p[k - 1][0] + 3 * q[0]) / 4, (p[k - 1][1] + 3 * q[1]) / 4], [(3 * q[0] + p[k + 1][0]) / 4, (3 * q[1] + p[k + 1][1]) / 4]]);
    return p;
  }
  const route = L.layerGroup().addTo(map);
  let badges = [], bounds = null;
  const line = (pts, o) => L.polyline(pts.map((p) => pt(p[0], p[1])), { pane: 'line', interactive: false, lineCap: 'round', lineJoin: 'round', ...o }).addTo(route);
  function drawRoute(it) {
    route.clearLayers(); badges = []; bounds = null; routeRooms = new Set(); map.removeLayer(lit);
    document.body.classList.toggle('routing', !!(it && it.route && it.route.legs.length));
    if (!it || !it.route || !it.route.legs.length) return;
    const css = getComputedStyle(document.documentElement), legs = it.route.legs;
    let here = bench.at, n = 0; const all = here ? [here] : [];
    const near = (a, b) => a && b && Math.hypot(a[0] - b[0], a[1] - b[1]) < 14;
    legs.forEach((leg, li) => {
      const colour = css.getPropertyValue(li === legs.length - 1 ? '--route' : '--first');
      if (!leg.ok) here = null;
      for (const s of leg.steps) {
        s.n = ++n; s.colour = colour;
        if (s.t === 'go' && near(s.at, s.to)) { const how = s.at[2] === 'exact' && s.to[2] === 'exact' ? 'exact' : 'room'; s.at = s.to = [(s.at[0] + s.to[0]) / 2, (s.at[1] + s.to[1]) / 2, how]; }   // the two sides of one door, a few pixels apart on the map
        if (s.scene) routeRooms.add(s.scene.toLowerCase());
        if (s.at && !(s.t === 'fight' && s.elsewhere)) {
          if (here && Math.hypot(here[0] - s.at[0], here[1] - s.at[1]) > 1.5) {
            const shift = li * .8, raw = inside(s.scene, here, s.at), p = raw && raw.map((q) => [q[0] + shift, q[1] + shift]);   // beside an earlier leg, not over it
            if (p) { line(p, { color: '#000', weight: 8, opacity: .75 }); line(p, { color: colour, weight: 4, dashArray: '8 8', className: 'guide' }); }
            else line([here, s.at], { color: '#d8d8d8', weight: 2.5, dashArray: '2 9' });   // no shape to follow: a thin grey guess
          }
          here = s.at; all.push(s.at);
        } else if (!s.at) here = null;
        if (s.t === 'ride' && s.at && s.to) {
          const [a, b] = [s.at, s.to], mx = (a[0] + b[0]) / 2, my = Math.min(a[1], b[1]) - Math.abs(a[0] - b[0]) * .12 - 12, arc = [];
          for (let t = 0; t <= 1.001; t += .04) arc.push([(1 - t) ** 2 * a[0] + 2 * t * (1 - t) * mx + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * my + t * t * b[1]]);
          line(arc, { color: '#000', weight: 6, opacity: .6 }); line(arc, { color: css.getPropertyValue('--ride'), weight: 3, dashArray: '2 9' });
        }
        if (s.t === 'go' || s.t === 'ride') { if (s.t === 'go' && s.at && s.to && s.at !== s.to) line([s.at, s.to], { color: '#d8d8d8', weight: 2.5, dashArray: '2 9' }); here = s.to || null; if (here) all.push(here); }
        const spot = s.at || (D.boxes[s.scene] && [D.boxes[s.scene][0] + D.boxes[s.scene][2] / 2, D.boxes[s.scene][1] + D.boxes[s.scene][3] / 2, 'room']);
        if (spot) badges.push({ s, spot, goal: li === legs.length - 1 && s === leg.steps[leg.steps.length - 1] });
      }
    });
    lit.addTo(map);
    bounds = L.latLngBounds(all.map((p) => pt(p[0], p[1])));
    placeBadges();
  }
  function badge(s, goal, label = s.n) {
    const b = el('div', `step${s.t === 'fight' ? ' fight' : ''}${goal ? ' goal' : ''}${s.at && s.at[2] === 'exact' ? '' : ' guess'}`, label);
    b.style.setProperty('--l', s.colour); return b;
  }
  const ranges = (ns) => ns.reduce((r, n) => { const l = r[r.length - 1]; if (l && n === l[1] + 1) l[1] = n; else r.push([n, n]); return r; }, []).map(([a, b]) => a === b ? a : b === a + 1 ? `${a}, ${b}` : `${a}\u2013${b}`).join(', ');
  const marks = L.layerGroup().addTo(map);
  function placeBadges() {   // steps too close to tell apart share one badge, at a true place: never moved aside
    marks.clearLayers();
    const groups = [], gap = small.matches ? 24 : 30;
    for (const b of [...badges].reverse()) {
      const p = map.latLngToLayerPoint(pt(b.spot[0], b.spot[1])), g = groups.find((q) => Math.abs(q.p.x - p.x) < gap + (q.list.length - 1) * 9 && Math.abs(q.p.y - p.y) < gap - 4);
      if (g) g.list.unshift(b); else groups.push({ p, list: [b] });
    }
    for (const { list } of groups) {
      const b = list[list.length - 1], e = badge(list.length > 1 && b.s.t === 'fight' ? { ...b.s, t: '' } : b.s, b.goal, ranges(list.map((q) => q.s.n))), tip = el('div');
      if (list.some((q) => !q.s.at || q.s.at[2] !== 'exact')) e.classList.add('guess');   // one uncertain step makes the shared badge uncertain
      for (const q of list) { q.e = e; tip.append(el('div', '', `${q.s.n}. ${q.s.text}`)); }
      L.marker(pt(b.spot[0], b.spot[1]), { zIndexOffset: 2000 + b.s.n, icon: L.divIcon({ className: '', html: e, iconSize: [0, 0] }) }).bindTooltip(tip, { direction: 'top', offset: [0, -16] }).addTo(marks);
    }
  }
  map.on('zoomend', () => { placeBadges(); drawPins(); });
  map.on('click', (e) => {   // a finger is wider than a pin: a near miss takes the nearest one
    if ($('#more').open && small.matches) { $('#more').open = false; return; }
    if (picked || !matchMedia('(pointer: coarse)').matches) return;
    const { clientX: x, clientY: y } = e.originalEvent, away = (p) => { const r = p.getBoundingClientRect(); return Math.hypot(r.x + r.width / 2 - x, r.y + r.height / 2 - y); };
    const [p] = [...document.querySelectorAll('.pin')].filter((q) => q.open).sort((a, b) => away(a) - away(b));
    if (p && away(p) < 26) p.open();
  });

  /* ── The phone's sheet: the list or the open page, at one of three heights ── */
  const SHEET = ['low', 'half', 'tall'], LOW = 56, tall = (n) => [LOW, innerHeight * .46, innerHeight * .88][n];
  let level = 1;
  function setSheet(n) { level = n; document.body.style.removeProperty('--sheet'); SHEET.forEach((c, k) => document.body.classList.toggle(c, k === n)); }
  const cover = () => tall(Math.min(level, 1));   // how much of the map it hides; at its tallest there is no map to speak of
  let drag = null;
  for (const e of [$('#grip'), $('#list header')]) {
    e.onpointerdown = (v) => { if (sheeted() && v.isPrimary && !v.target.closest('#dock, #hj')) { drag = { y: v.clientY, h: $('#list').offsetHeight, by: 0 }; e.setPointerCapture(v.pointerId); } };
    e.onpointermove = (v) => {
      if (!drag) return;
      drag.by = drag.y - v.clientY; if (Math.abs(drag.by) < 6) return;
      document.body.classList.add('dragging'); document.body.style.setProperty('--sheet', Math.max(LOW, Math.min(tall(2), drag.h + drag.by)) + 'px');
    };
    e.onpointerup = e.onpointercancel = () => {   // to the nearest height, leaning the way it was pulled
      if (!drag) return;
      const { h, by } = drag; drag = null; document.body.classList.remove('dragging'); if (Math.abs(by) < 6) return;
      const to = h + by + Math.sign(by) * 70; setSheet([0, 1, 2].sort((a, b) => Math.abs(tall(a) - to) - Math.abs(tall(b) - to))[0]); pulled = true; setTimeout(() => { pulled = false; }, 50);
    };
    e.onclick = (v) => { if (sheeted() && !pulled && !v.target.closest('#dock, #hj')) setSheet(level === 1 ? 0 : 1); };
  }
  let pulled = false;   // the click that ends a pull is not a tap
  function fit(b, max = 2.6) {
    const own = picked || wish || who, low = sheeted(), d = $('#detail').getBoundingClientRect(), beside = innerWidth > 1250;   // the detail panel is over the list, or across from it
    const named = (wish || who) && !picked, tight = small.matches && !low, side = tight ? 14 : named ? 60 : 30, left = low ? side : Math.max($('#list').getBoundingClientRect().right, beside ? 0 : d.right) + side, right = low || tight ? side : beside && own ? 440 : named ? 70 : 40;
    map.fitBounds(b, { paddingTopLeft: [left, own ? 70 : 24], paddingBottomRight: [right, low ? cover() + (named ? 50 : 30) : named ? 50 : own ? 90 : 24], maxZoom: max, animate: false });
  }

  /* ── Feedback: hands the note and what's on screen to a Claude session.
     Only when the page was drawn with SSMAP_CLAUDE_CWD, the checkout a desktop session opens in. ── */
  const fix = $('#fix'), say = $('#say'), DRAFT = 'ssmap-draft';
  fix.hidden = !D.ask.cwd;
  const prompt = () => {
    const i = picked, c = map.getCenter();
    return [`Improve the Silksong map${D.ask.url ? ` (${D.ask.url})` : ''}: ${say.value.trim()}`, '',
      `Source: the silksong-map repo you are in; its README says how to check a change.`, '',
      `On screen: map from ${document.lastModified}, Act ${D.save.act}, last bench ${bench.name} (${bench.scene}), centre ${Math.round(c.lng)},${Math.round(-c.lat)} zoom ${map.getZoom().toFixed(1)}, window ${innerWidth}x${innerHeight}.`, ...(jbox.hidden ? [] : ['On the Hunter\'s Journal page, not the map.']),
      ...(wish ? [`Wish open: ${wish.name}, ${STANDS[wish.state]}${wish.of ? `, ${wish.n} of ${wish.of}` : ''}`] : who ? [`Person open: ${who.name}`] : []), ...(i ? [`Selected: ${i.n} (${i.scene}), ${i.v}`] : []),
      ...(i && i.route ? [`Route shown: ${i.route.legs.map((l) => l.steps.map((s) => `${s.n}. ${s.text}`).join('; ')).join(' | ').slice(0, 1500)}`] : [])].join('\n');
  };
  say.value = sessionStorage.getItem(DRAFT) || ''; fix.open = !!say.value;
  const TRY = 'ssmap-try'; say.oninput = () => { sessionStorage.setItem(DRAFT, say.value); sessionStorage.removeItem(TRY); };   // TRY: the note's id. The server opens one session per id, so a note sent twice is safe
  // Served by a web server, ss-improve.py behind it starts the session. Opened as a file, a link opens a terminal in the repo.
  const status = $('#asked'), ASKED = 'ssmap-asked';
  const told = (r) => {
    status.textContent = `Claude is on it, on ${r.host}, in the Rex session ${r.session}. `;
    if (/^https:\/\/claude\.ai\//.test(r.url)) status.append(Object.assign(document.createElement('a'), { href: r.url, target: '_blank', rel: 'noopener', textContent: 'Open it in Claude' }));
    else status.append('It has no link yet: open that session in Rex, it may be asking something.');
  };
  try { const r = JSON.parse(sessionStorage.getItem(ASKED)); if (r) { told(r); fix.open = true; } } catch { /* nothing kept */ }   // a new save reloads the page
  let asking = false;
  $('#ask').onclick = async (e) => {
    if (location.protocol === 'file:') {
      e.currentTarget.target = ''; e.currentTarget.href = `claude-cli://open?cwd=${encodeURIComponent(D.ask.cwd)}&q=${encodeURIComponent(prompt())}`;
      sessionStorage.removeItem(DRAFT); return;
    }
    e.preventDefault(); if (asking) return;
    if (!say.value.trim()) { status.textContent = 'Write what should change first.'; say.focus(); return; }
    const b = $('#ask'), busy = (on) => { asking = say.readOnly = on; b.setAttribute('aria-disabled', on); b.textContent = on ? 'Starting...' : 'Start a Claude session'; };
    busy(true); status.textContent = 'Starting a session, this can take half a minute...';
    try {
      const id = sessionStorage.getItem(TRY) || crypto.randomUUID(); sessionStorage.setItem(TRY, id);
      const a = await fetch('/improve', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, note: say.value, prompt: prompt() }) }).catch(() => { throw new Error('no answer, so it may have started. Try again: the same note never starts two'); });
      const r = await a.json().catch(() => ({})); if (!a.ok) throw new Error(r.error || `the server answered ${a.status}`);
      told(r); say.value = ''; sessionStorage.removeItem(DRAFT); sessionStorage.removeItem(TRY); sessionStorage.setItem(ASKED, JSON.stringify(r));
    } catch (err) { status.textContent = `No session yet: ${err.message}. Your note is still here.`; }
    busy(false);
  };
  $('#copy').onclick = async (e) => {
    const b = e.currentTarget; b.textContent = await navigator.clipboard.writeText(prompt()).then(() => 'Copied', () => 'Copying failed');
    setTimeout(() => { b.textContent = 'Copy the prompt'; }, 2000);
  };

  /* ── Panels ── */
  const KEPT = 'ssmap-filters'; let kept = {}, doneOpen = false;
  const keep = (k, v) => { kept[k] = v; try { localStorage.setItem(KEPT, JSON.stringify(kept)); } catch { /* not kept */ } };
  const pick = (i, move) => { const w = wish && (!i || wish.all.includes(i)) ? wish : null; show(w, i, move, w && who); };   // a part keeps its wish open, anything else leaves it
  function show(w, i, move = true, p = null) {   // p: the person whose page this is, or the one it was opened from
    const was = picked || wish || who; wish = w; picked = i; who = p; location.replace('#' + encodeURIComponent([w ? `wish:${w.name}` : p && !i && `who:${p.name}`, i && i.n].filter(Boolean).join('|')));
    if ((w || p) && !was) $('#more').open = false;   // the filters don't touch a wish's pins, only cover them
    if (!i) marks.clearLayers();
    document.body.classList.toggle('wishing', !!w); if (w || i || p) setSheet(1);
    drawRoute(i); detail(); drawPins(); rows();
    const f = w || i || p ? $('#detail') : was && [...$('#list').querySelectorAll('[data-n]')].find((r) => r.offsetParent && r.dataset.n === (was.name || was.n)); if (f) f.focus({ preventScroll: true });   // the button pressed is gone or covered: keep the keyboard's place
    if (w && !i && move) frame(w); if (p && !w && !i && move) go(p);
    if (i && move) { if (bounds) fit(bounds.pad(.06)); else if (i.at) fit(L.latLngBounds([pt(i.at[0], i.at[1])]), 1.5); }
  }
  /* A table of ways through: each row is one that works by itself */
  const move = (m) => {
    const e = el('span', `mv${m.no ? ' no' : ''}`), pic = m.i && D.moves[m.i];
    if (pic) { const g = el('img'); g.src = pic; g.alt = ''; e.append(g); }
    e.append(m.n + (m.x ? ` \u00d7${m.x}` : '') + ({ left: ' \u2190', right: ' \u2192', both: ' \u2194' }[m.d] || ''));
    if (m.d) e.title = { left: 'To the left', right: 'To the right', both: 'Both ways' }[m.d];
    if (m.no) e.title = 'You don\'t have this'; return e;
  };
  function ways(u, name) {
    const t = el('table', 'ways'), MOST = 5, row = (r, i) => {
      const tr = el('tr'), a = el('td', r.no ? '' : 'can', r.no ? '\u2715' : '\u2713'), b = el('td'); a.title = r.no ? 'Not with what you have' : 'You can do this'; a.setAttribute('aria-label', a.title);
      b.append(...r.m.map(move)); if (r.hard) b.append(el('span', 'mv tricky', 'tricky')); tr.append(a, b); tr.hidden = i >= MOST; return tr;
    };
    if (name) t.append(el('caption', '', name));
    if (u.all.length) { const tr = el('tr', 'all'), b = el('td'); b.colSpan = 2; b.append('Always: ', ...u.all.map(move)); tr.append(b); t.append(tr); }
    if (u.any.length > 1) { const tr = el('tr'), h = el('th', '', u.all.length ? 'And any one of these' : 'Any one of these'); h.colSpan = 2; tr.append(h); t.append(tr); }
    const rows = u.any.map(row); t.append(...rows);
    if (rows.length > MOST) { const tr = el('tr'), b = el('td'), more = el('button', 'back wide', `${rows.length - MOST} more ways`); b.colSpan = 2; more.onclick = () => { rows.forEach((r) => { r.hidden = false; }); tr.remove(); }; b.append(more); tr.append(b); t.append(tr); }
    return t;
  }
  function detail() {
    const box = $('#detail'), i = picked; $('#rows').before(fix); box.hidden = !i && !wish && !who; box.replaceChildren();
    if (!i) { if (wish) wishPage(box, wish); else if (who) personPage(box, who); return; }
    const back = el('button', 'back close', 'Close'); back.onclick = () => show(null, null);
    if (wish) { const b = el('button', 'back to', `\u2039 ${wish.name}`); b.setAttribute('aria-label', `Back to ${wish.name}`); b.onclick = () => pick(null); box.append(back, b); }
    const v = el('div', `verdict c-${i.c}`); v.append(el('i', 'g'), el('span', '', ['reach', 'tricky', 'wish', 'accept', 'noroute'].includes(i.c) ? VERDICT[i.c][0] : i.v[0] + i.v.slice(1).replace(/^(FTER|LOCKED)/, (m) => m.toLowerCase())));
    if (!wish) { box.append(back); if (who) toPerson(box); }
    box.append(el('h2', '', i.n), v);
    if (i.shop) box.append(trader(i));
    for (const w of wishOf(i)) if (w !== wish) box.append(wishRow(w));
    if (i.desc) box.append(el('p', 'note', `${i.item}: ${i.desc}`));
    if (i.wiki) {
      const wiki = el('a', '', `${i.item} on the wiki`); wiki.href = i.wiki; wiki.target = '_blank'; wiki.rel = 'noopener';
      const p = el('p', 'note'); p.append(wiki); box.append(p);
    }
    const prey = entryOf(i);
    if (prey.length) box.append(el('h3', '', 'For the Hunter\'s Journal'), ...prey.map((e) => entryRow(e, i)));
    if (i.prey) box.append(el('p', 'note', 'The way goes to the room, not to each enemy in it. Most come back after a rest at a bench.'));
    const poor = i.shop && i.shop.price > D.save.rosaries && (i.c === 'reach' || i.c === 'tricky');
    if (poor) box.append(el('p', 'note', 'You can get there now, but not pay for it yet.')); else if (VERDICT[i.c][1]) box.append(el('p', 'note', VERDICT[i.c][1]));
    if (i.wish) box.append(el('p', 'note', `The wish: ${i.wish[0]} (${{ accepted: 'you have accepted it', 'not taken': 'you haven\'t accepted it yet' }[i.wish[1]]})`));
    if (!i.sure) box.append(el('p', 'note warn', 'The save can\'t say whether you already have this.'));
    if (!i.at) box.append(el('p', 'note warn', 'Its place is unknown, so it has no pin.')); else if (PLACE[i.at[2]]) box.append(el('p', 'note warn', PLACE[i.at[2]]));
    if (i.tip) box.append(el('p', 'note', i.tip));
    if (i.asks) box.append(el('p', 'note', 'Needed there:'), ways(i.asks, '')); else if (i.req && !/^(nothing|none)\.?$/i.test(i.req)) box.append(el('p', 'note', `Needed there: ${i.req}`));
    box.append(fix);
    if (!i.route) { if (i.c === 'blocked') box.append(el('p', 'note', 'No route is drawn because the checker finds no way there yet.')); return; }
    for (const t of i.route.notes) box.append(el('p', 'note warn', t));
    i.route.legs.forEach((leg, li) => {
      const last = li === i.route.legs.length - 1, h = el('h3', '', i.route.legs.length > 1 ? (last ? `Then: ${leg.to}` : `First: ${leg.to}`) : `From ${bench.name}`);
      const ol = el('ol'); h.style.setProperty('--l', leg.steps[0].colour);
      for (const s of leg.steps) {
        const li2 = el('li'), t = el('div'); li2.tabIndex = 0;
        t.append(el('span', '', { fight: 'Beat ', get: 'Pick up ' }[s.t] ? { fight: 'Beat ', get: /^Boss: /.test(s.text) ? 'Beat ' : i.shop && s.text === i.n ? 'Buy ' : 'Get ' }[s.t] + s.text.replace(/^Boss: /, '') : s.text));
        t.append(el('small', '', (s.room || s.area) + (s.next ? `, into ${s.next}` : '') + (s.t === 'fight' && s.elsewhere ? ' (not on this path, but it has to be beaten)' : '') + (s.at ? s.at[2] === 'exact' ? '' : ' (place not exact)' : ' (place unknown)')));
        if (s.how) t.append(el('small', 'how', s.how));
        if (s.uses && s.uses.length) { const d = el('details'); d.open = s.t === 'get'; d.append(el('summary', '', 'What this room asks'), ...s.uses.map((u, k) => ways(u, s.uses.length > 1 ? `Part ${k + 1} of ${s.uses.length}` : ''))); d.onclick = (e) => e.stopPropagation(); t.append(d); }
        li2.append(badge(s, false), t);
        li2.onclick = () => { const b = badges.find((q) => q.s === s); if (!b) return; setSheet(1); map.setView(pt(b.spot[0], b.spot[1]), Math.max(map.getZoom(), 2.5), { animate: false }); if (sheeted()) map.panBy([0, cover() / 2], { animate: false }); b.e.classList.add('flash'); };
        li2.onkeydown = (e) => { if (e.key === 'Enter') li2.click(); };
        ol.append(li2);
      }
      box.append(h, ol);
    });
    box.append(el('p', 'note', 'Exits come from the game\'s files; the room names are the randomizer\'s. The dashed line inside a room only follows its shape on the map, not the jumps.'));
    const whole = el('button', 'back', 'Show the whole route'); whole.style.float = 'none'; whole.style.margin = '12px 0 4px'; whole.onclick = () => { setSheet(1); fit(bounds.pad(.06)); }; box.append(whole);
    box.scrollTop = 0;
  }
  const wishHit = (w) => ['quest wish', w.name, w.asks, w.giver, w.hand, w.reward, ...w.parts.map((p) => p.n)].join(' ').toLowerCase().includes(query);
  const personHit = (p) => [p.name, p.area, p.says || '', p.by ? 'shop vendor' : '', ...p.wares.map((i) => i.n), ...(p.more || []).map((m) => m.item), ...p.wishes.map((w) => w.name)].join(' ').toLowerCase().includes(query);
  function setTab(t) { if (t !== tab) { tab = t; $('#rows').scrollTop = 0; keep('tab', t); } }
  function itemRow(i) {
    const r = el('button', `row${i === picked ? ' on' : ''}`), t = el('span', '', i.n); r.dataset.n = i.n; r.innerHTML = `<img alt="" src="${iconOf(i)}">`;
    t.append(el('small', '', [i.for ? `For ${i.for.join(', ')}` : '', i.prey ? i.prey.map((p) => p[0]).join(', ') : '', i.area, i.c === 'after' || i.c === 'blocked' ? said(i) : steps(i), i.sure ? '' : 'maybe taken'].filter(Boolean).join(', ')));
    r.append(t); if (i.shop && i.c !== 'taken') r.append(price(i.shop)); r.onclick = () => pick(i === picked ? null : i); return r;
  }
  /* ── Where to go next: each trip is an area with what one visit gets done there, and what its way passes. ss-map.py suggest() picks them ── */
  const plural = (n, s) => `${n} ${s}${n === 1 ? '' : /[^aeiou]y$/.test(s) ? '' : 's'}`.replace(/([^aeiou])y$/, (m, c) => n === 1 ? m : `${c}ies`);
  function trips(box) {
    if (!D.next.length) return;
    box.append(el('h3', '', 'Where to go next'));
    D.next.forEach((t, n) => {
      const key = `trip:${t.area}`, d = el('details', 'trip'), s = el('summary', 'score'), words = el('span'), stops = t.stops.map((p) => [D.items.find((i) => i.n === p.n), p]), kinds = new Map();
      for (const [i] of stops) if (i.k !== 'Hunt' && i.k !== 'Boss') kinds.set(i.k, (kinds.get(i.k) || 0) + 1);
      if (!unfolded.has('trips') && !n) unfolded.add(key);   // the best one starts open
      const gets = [t.entries.length && `fills ${plural(t.entries.length, 'journal entry')}`, ...[...kinds].map(([k, c]) => plural(c, k.toLowerCase()))].filter(Boolean).join(', ');
      words.append(el('span', '', t.area), el('small', '', `${plural(t.rooms, 'room')} there and around: ${gets || 'kills for the journal'}`));
      if (t.later.length) words.append(el('small', 'warn', `To come back for: ${t.later.slice(0, 2).join(', ')}${t.later.length > 2 ? ` and ${t.later.length - 2} more` : ''}`));
      s.append(el('b', 'num', n + 1), words); d.open = unfolded.has(key); d.ontoggle = () => { unfolded.add('trips'); d.open ? unfolded.add(key) : unfolded.delete(key); };
      d.append(s, ...stops.map(([i, p]) => { const r = itemRow(i), t = r.querySelector('small'); if (p.by) t.prepend('On the way. '); return r; })); box.append(d);
    });
    box.append(el('p', 'note', `From your last bench, most done for the rooms crossed.${D.done.sea.names.length ? ' The Sea of Sorrow is left out: no routes are known there.' : ''}`));
  }

  /* ── The Hunter's Journal: a page of its own at /hunters-journal (#journal in a file), the same document so the way back is instant ── */
  const hosted = location.protocol !== 'file:', due = D.journal.filter((e) => !e.optional), fullOnes = due.filter((e) => e.full).length, jbox = $('#journal');
  const preyAt = (e, i) => (i.prey && i.prey.find((p) => p[0] === e.name) || [0, 1])[1];
  const entryIcon = (e) => { const g = el('img'); g.src = D.icons[`journal:${e.name}`] || D.icons.Farsight; g.alt = ''; return g; };
  const kills = (e) => bar({ n: Math.min(e.n, e.need), of: e.need });
  function entryRow(e, i) {   // on the page of a room or a boss
    const r = el('button', 'row wish'), t = el('span', '', e.name); r.style.setProperty('--c', 'var(--goal)');
    t.append(el('small', '', [i.prey && `${preyAt(e, i)} here`, e.fills && `Also fills ${e.fills.join(', ')}`, e.how].filter(Boolean).join('. '))); r.append(entryIcon(e), t, kills(e)); r.onclick = () => openJournal(e.name); return r;
  }
  function entryCard(e) {
    const d = el('details', 'entry'), s = el('summary'), t = el('span', '', e.name), at = e.spots.map(([n, k]) => [D.items.find((i) => i.n === n), k]), [best, many] = at[0] || [];
    const line = e.full ? '' : best ? [best.area, best.c === 'reach' || best.c === 'tricky' ? steps(best) : said(best), best.prey && `${many} there`].filter(Boolean).join(', ') : e.how ? 'Anywhere' : e.later ? 'Comes in Act 3' : 'Not out there now';
    if (line) t.append(el('small', '', line)); if (e.optional) t.append(el('small', '', 'Not needed for the full journal'));
    s.append(entryIcon(e), t, kills(e)); d.append(s); d.dataset.n = e.name;
    if (e.how) d.append(el('p', 'note', e.how));
    if (e.by) d.append(el('p', 'note', `Beating ${e.by.join(' or ')} fills this one too.`));
    if (e.fills) d.append(el('p', 'note', `Once full, it also fills ${e.fills.join(', ')}.`));
    for (const [i, k] of at) {
      const b = el('button', `part c-${i.c}`), w = el('span', '', i.item), m = el('small'); m.append(el('i', 'g'), [i.area, said(i), steps(i), i.prey && `${k} there`].filter(Boolean).join(', ')); w.append(m);
      b.append(w); b.onclick = () => closeJournal(i); d.append(b);
    }
    if (e.more) d.append(el('p', 'note', `And ${plural(e.more, 'more room')}.`));
    if (!at.length && !e.full && !e.how) d.append(el('p', 'note', e.later ? 'None of its places has it before Act 3.' : 'The places it is known from are cleared, or wait for something the map can\'t see.'));
    return d;
  }
  let jquery = '';
  function drawJournal(open) {
    const top = el('header'), back = el('button', 'back to', '\u2039 Map'), hero = el('div', 'hero'), ring = el('b', 'ring', `${Math.floor(100 * fullOnes / due.length)}%`), words = el('div'), find = el('input'), list = el('div', 'entries');
    back.onclick = () => closeJournal(); ring.style.setProperty('--p', `${100 * fullOnes / due.length}%`);
    const state = (e) => { const c = e.spots.length && D.items.find((i) => i.n === e.spots[0][0]).c; return e.full ? 3 : c === 'reach' || c === 'tricky' || (!c && e.how) ? 0 : c === 'after' || c === 'accept' || c === 'wish' || c === 'noroute' ? 1 : 2; };
    const walk = (e) => e.spots.length ? far(D.items.find((i) => i.n === e.spots[0][0])) : 99, now = due.filter((e) => state(e) === 0).length;
    words.append(el('b', '', `${fullOnes} of ${due.length} entries full`), el('small', '', `${now} more can be worked on now`), el('small', '', 'Nearest to your last bench first')); hero.append(ring, words);
    find.type = 'search'; find.placeholder = 'Search an enemy or area'; find.setAttribute('aria-label', find.placeholder); find.value = jquery;
    const fill = () => {
      const has = (e) => [e.name, ...e.spots.map(([n]) => { const i = D.items.find((o) => o.n === n); return `${i.area} ${i.n}`; })].join(' ').toLowerCase().includes(jquery); list.replaceChildren();
      ['You can hunt these now', 'Something else comes first', 'Out of reach for now', 'Full'].forEach((title, n) => {
        const l = D.journal.filter((e) => state(e) === n && has(e)); if (!l.length) return; if (n < 3) l.sort((a, b) => walk(a) - walk(b) || (b.n / b.need) - (a.n / a.need));
        const g = el('div', 'grid'), box = el('details', `c-${['reach', 'after', 'blocked', 'taken'][n]}`), s = el('summary', 'head'); s.append(el('i', 'g'), `${title} (${l.length})`); box.open = n < 3 || !!jquery; g.append(...l.map(entryCard)); box.append(s, g); list.append(box);
      });
      if (!list.children.length) list.append(el('p', 'none', 'No entry matches.'));
    };
    find.oninput = () => { jquery = find.value.trim().toLowerCase(); fill(); }; fill();
    top.append(back, el('h1', '', 'Hunter\'s Journal')); jbox.replaceChildren(top, hero, find, list, fix);
    if (open) { const c = [...jbox.querySelectorAll('.entry')].find((d) => d.dataset.n === open); if (c) { c.parentElement.parentElement.open = c.open = true; c.scrollIntoView({ block: 'center' }); c.firstChild.focus({ preventScroll: true }); } }
  }
  const onJournal = () => hosted ? /\/hunters-journal\/?$/.test(location.pathname) : location.hash === '#journal';
  function turn(open) {   // shows the page the address names
    const on = onJournal(); document.body.classList.toggle('journaling', on); jbox.hidden = !on; document.title = on ? 'Hunter\'s Journal' : 'Pharloom route map';
    if (on) { jquery = ''; drawJournal(open); } else { jbox.replaceChildren(); detail(); map.invalidateSize(); }
  }
  const openJournal = (name) => { history.pushState(null, '', hosted ? '/hunters-journal' : '#journal'); turn(name); };
  const closeJournal = (i) => { history.pushState(null, '', hosted ? '/' : '#'); turn(); if (i) return pick(i); if (picked || wish || who) show(wish, picked, false, who); else $('#hj').focus({ preventScroll: true }); };
  addEventListener('popstate', () => { if (onJournal() === jbox.hidden) turn(); });
  { const b = $('#hj'), g = el('img'); g.src = D.icons.Farsight; g.alt = ''; b.append(g, el('span', '', 'Journal')); b.title = `Hunter's Journal, ${fullOnes} of ${due.length}`; b.setAttribute('aria-label', `Hunter's Journal, ${fullOnes} of ${due.length} entries full`);
    b.onclick = (v) => { if (v.ctrlKey || v.metaKey || v.shiftKey) return; v.preventDefault(); openJournal(); }; if (!hosted) b.href = '#journal'; }

  const unfolded = new Set();   // the parts of the percentage the player has opened
  function completion(box) {   // the percentage, what makes it up, and under each part what is left of it
    const s = D.save, { rows: parts, sea, more } = D.done, top = el('div', 'hero'), ring = el('b', 'ring', `${s.pct}%`), words = el('div'), full = 100 + sea.of, points = (n) => `${n} point${n === 1 ? '' : 's'}`;
    ring.style.setProperty('--p', `${Math.min(100, s.pct)}%`);
    words.append(el('b', '', s.pct >= full ? 'Everything done' : s.pct >= 100 ? `${points(full - s.pct)} to the full ${full}%` : `${points(100 - s.pct)} to 100%`), el('small', '', `Act ${s.act}, ${s.played} hour${s.played === 1 ? '' : 's'} played`), el('small', '', `Last bench: ${bench.name}`));
    top.append(ring, words); box.append(top); trips(box);
    const line = (p, note, inner) => {   // one part: a bar with a segment for each point, and a fold if there is something to list
      const head = el(inner ? 'summary' : 'div', `score${p.n >= p.of ? ' full' : ''}`), img = el('img'), t = el('span'), b = el('i', p.of > 10 ? '' : 'cut'), name = el('span', '', p.name); img.src = D.icons[p.icon]; img.alt = '';
      b.style.setProperty('--p', `${100 * (p.n + (p.part || 0) / (p.per || 1)) / p.of}%`); b.style.setProperty('--n', p.of);
      name.append(el('b', '', `${p.n} of ${p.of}`)); t.append(name, b); if (note) t.append(el('small', '', note)); head.append(img, t);
      if (!inner) return box.append(head);
      const d = el('details'); d.open = unfolded.has(p.name); d.ontoggle = () => { d.open ? unfolded.add(p.name) : unfolded.delete(p.name); }; d.append(head, ...inner); box.append(d);
    };
    box.append(el('h3', '', 'What the 100% counts'));
    for (const p of parts) {
      const left = p.left.map((n) => D.items.find((i) => i.n === n)).sort((a, b) => Object.keys(VERDICT).indexOf(a.c) - Object.keys(VERDICT).indexOf(b.c) || far(a) - far(b)), now = left.filter((i) => i.c === 'reach' || i.c === 'tricky').length;
      line(p, [p.part ? `${p.part} of ${p.per} toward the next` : '', left.length ? `${left.length} to find, ${now || 'none'} reachable now` : ''].filter(Boolean).join('. '), left.length && left.map(itemRow));
    }
    box.append(el('h3', '', `Past 100%, up to ${full}%`)); line(sea, sea.names.length ? `Left: ${sea.names.join(', ')}` : '');
    box.append(el('h3', '', 'Not part of the percentage')); for (const p of more) line(p);
  }
  const TABS = { items: 'Items', wishes: 'Wishes', people: 'People', done: 'Completion' };
  function rows() {
    const box = $('#rows'), list = listed().filter((i) => i !== picked || on.v.has(i.c)), log = D.wishes.filter(wishHit), folk = people.filter(personHit), at = box.scrollTop; box.replaceChildren();
    for (const b of $('#tabs').children) { b.setAttribute('aria-pressed', b.dataset.tab === tab); const n = { items: list, wishes: log, people: folk }[b.dataset.tab]; b.textContent = TABS[b.dataset.tab] + (query && n ? ` (${n.length})` : ''); }
    $('#mine').hidden = tab !== 'items' || !!query; $('#mine').replaceChildren(...D.wishes.filter((w) => w.state === 'open').sort((a, b) => b.num.size - a.num.size).map((w) => {   // the accepted ones, a click away from the items too
      const b = chip(`wish:${w.name}`, '<i class="g"></i>', w === wish, () => show(w === wish && !picked ? null : w, null)); b.classList.add('w-open'); b.dataset.n = w.name; b.append(wishIcon(w), w.name); if (w.of) b.append(' ', el('b', '', `${w.n}/${w.of}`)); return b;
    }));
    const group = (l, title, state) => { if (l.length) { const h = el('h3', `w-${state}`); h.append(el('i', 'g'), `${title} (${l.length})`); box.append(h, ...l.map((w) => { const r = wishRow(w); r.dataset.n = w.name; return r; })); } };
    if (tab === 'wishes') {
      const of = (s) => log.filter((w) => w.state === s), done = of('done');
      group(of('open').sort((a, b) => b.num.size - a.num.size), 'Accepted', 'open'); group(of('offered'), 'You can accept now', 'offered');
      group(of('later').sort((a, b) => !!b.num.size - !!a.num.size), 'Waiting for something', 'later');
      if (done.length) { const d = el('details'), s = el('summary', 'w-done'); s.append(el('i', 'g'), `Finished (${done.length})`); d.open = !!query || doneOpen || (wish && wish.state === 'done'); d.ontoggle = () => { if (!query) doneOpen = d.open; }; d.append(s, ...done.map((w) => { const r = wishRow(w); r.dataset.n = w.name; return r; })); box.append(d); }
    } else if (tab === 'people') {
      const busy = (p) => p.does.some(([, s]) => s !== 'not on offer yet') ? 2 : p.does.length || p.more ? 1 : 0;
      for (const [title, l] of [['Shops', folk.filter((p) => p.by)], ['Wish givers', folk.filter((p) => p.giver && !p.by)], ['Others', folk.filter((p) => p.says)]]) if (l.length) box.append(el('h3', '', `${title} (${l.length})`), ...l.sort((a, b) => busy(b) - busy(a) || a.name.localeCompare(b.name)).map(personRow));
    } else if (tab === 'done') completion(box);
    else if (query) group(log.filter((w) => w.name.toLowerCase().includes(query)), 'Wishes', 'open');
    for (const c of tab === 'items' ? Object.keys(VERDICT) : []) {
      const part = list.filter((i) => i.c === c).sort((a, b) => far(a) - far(b)); if (!part.length) continue;
      const h = el('h3', `c-${c}`); h.append(el('i', 'g'), `${VERDICT[c][0]} (${part.length})`); box.append(h);
      box.append(...part.map(itemRow));
    }
    if (!box.children.length) box.append(el('p', 'none', tab === 'wishes' ? 'No wish matches. Try another word, or look under Items.' : tab === 'people' ? 'Nobody matches. Try another word, or look under Items.' : 'Nothing matches. Try another word or turn a filter on.'));
    box.scrollTop = at; const cur = box.querySelector('.on'); if (cur) cur.scrollIntoView({ block: 'nearest' });
  }
  const chip = (key, html, pressed, click) => { const b = el('button', 'chip'); b.dataset.key = key; b.innerHTML = html; b.setAttribute('aria-pressed', pressed); b.onclick = () => { const p = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', p); click(p); }; return b; };
  const flip = (set, k) => (p) => { p ? set.add(k) : set.delete(k); drawPins(); rows(); count(); };
  const count = () => { for (const b of $('#kinds').querySelectorAll('.chip')) { const n = D.items.filter((i) => i.k === b.dataset.key && on.v.has(i.c)).length; b.querySelector('span').textContent = n; b.hidden = !n; } };   // what the verdict chips let through
  for (const c of Object.keys(VERDICT)) { const b = chip(c, `<i class="g"></i>${VERDICT[c][0].replace('another', 'a')}`, on.v.has(c), flip(on.v, c)); b.classList.add(`c-${c}`); $('#verdicts').append(b); }
  for (const [k, ic] of D.kinds) $('#kinds').append(chip(k, `<img alt="" src="${D.icons[ic]}">${k} <span></span>`, on.k.has(k), flip(on.k, k)));
  $('#layers').append(chip('spots', 'Benches and stations', false, (p) => p ? spots.addTo(map) : spots.remove()), chip('areas', 'Area names', true, (p) => { map.getPane('area').style.display = p ? '' : 'none'; }),
    chip('unmapped', 'Rooms not mapped yet', true, (p) => { showAll = p; base.redraw(); }));
  if (caravan) $('#layers').prepend(chip('caravan', `<img alt="" src="${D.icons.caravan}">Flea Caravan`, true, (p) => { p ? caravan.addTo(map) : caravan.remove(); placeNames(); }));
  $('#q').oninput = (e) => { query = e.target.value.trim().toLowerCase(); if (query && tab === 'done') setTab('items'); drawPins(); rows(); };
  $('#q').onfocus = () => setSheet(2);   // room for the results above the keyboard
  for (const b of $('#tabs').children) b.onclick = () => { setTab(b.dataset.tab); rows(); };
  $('#fold').onclick = () => $('#list').classList.toggle('folded');
  let side = false;   // the player wants the sidebar on an upright phone too
  const zoom = L.control.zoom({ position: 'bottomright' }).addTo(map);
  function layout() {   // the one place that decides: a sheet on an upright phone unless told otherwise, else a sidebar, narrow on any phone
    const may = small.matches && upright.matches, sheet = may && !side, c = document.body.classList, b = $('#dock');
    c.toggle('sheet', sheet); c.toggle('compact', !sheet && (small.matches || innerHeight <= 520));
    b.hidden = !may; b.title = sheet ? 'Show as a sidebar' : 'Show at the bottom'; b.setAttribute('aria-label', b.title); zoom.setPosition(sheet ? 'topright' : 'bottomright');
  }
  $('#dock').onclick = () => { side = !side; keep('side', side); layout(); setSheet(1); }; addEventListener('resize', layout);
  const tuck = (t) => { document.body.classList.toggle('tucked', t); $('#untuck').hidden = !t; };
  $('#tuck').onclick = () => tuck(true); $('#untuck').onclick = () => tuck(false);
  for (const box of document.querySelectorAll('#more .chips')) {   // each group of chips gets its own pair of buttons
    const head = el('div', 'group'); head.append(el('b', '', box.getAttribute('aria-label')));
    for (const [text, want] of [['Show all', 'true'], ['Hide all', 'false']]) {
      const b = el('button', '', text); b.setAttribute('aria-label', `${text}: ${box.getAttribute('aria-label')}`); head.append(b);
      b.onclick = () => { for (const c of box.querySelectorAll('.chip')) if (c.getAttribute('aria-pressed') !== want) c.click(); };
    }
    box.prepend(head);
  }
  const key = (stroke, dash, w, t) => `<span><svg><line x1="2" y1="6" x2="32" y2="6" stroke="${stroke}" stroke-width="${w}" stroke-dasharray="${dash}" stroke-linecap="round"/></svg>${t}</span>`;
  $('#legend').innerHTML = '<span><b class="step" style="--l:var(--route);min-width:20px;padding:0;height:20px;font-size:11px;line-height:16px">1</b>Exit or item, placed from the game\'s files</span><span><b class="step guess" style="min-width:20px;padding:0;height:20px;font-size:11px;line-height:16px">1</b>Place not exact</span>'
    + key('#ff5c5c', '8 8', 4, 'Way through a room: follows its shape on the map, not the jumps') + key('#5fe0e6', '2 9', 3, 'Ride') + key('#d8d8d8', '2 9', 2.5, 'Guess');
  addEventListener('keydown', (e) => { if (!jbox.hidden) { if (e.key === 'Escape') closeJournal(); return; } if (e.key === 'Escape' && (picked || wish || who)) picked && wish ? pick(null) : show(null, null, true, picked || wish ? who : null); if (e.key === '/' && e.target !== $('#q') && e.target !== say) { e.preventDefault(); $('#q').focus(); } });

  // Filters outlast a reload: only the chips the player has flipped are kept, so a new kind still starts at its default.
  const filters = [...document.querySelectorAll('#more .chip')];
  try { kept = JSON.parse(localStorage.getItem(KEPT)) || {}; } catch { /* storage off or garbled: the defaults */ }
  side = kept.side === true; layout();
  map.setView(pt(M.W / 2, M.H / 2), 0);
  fit(L.latLngBounds([pt(280, 200), pt(2420, 1950)]), 1);
  for (const b of filters) if (kept[b.dataset.key] !== undefined && String(kept[b.dataset.key]) !== b.getAttribute('aria-pressed')) b.click();
  for (const b of filters) b.addEventListener('click', () => keep(b.dataset.key, b.getAttribute('aria-pressed') === 'true'));
  if (Object.hasOwn(TABS, kept.tab)) tab = kept.tab;
  drawPins(); rows(); count();
  const [want, part] = decodeURIComponent(onJournal() ? '' : location.hash.slice(1)).toLowerCase().split('|'), named = (l, k, n) => n && l.find((o) => o[k].toLowerCase() === n);
  const person = want?.startsWith('who:') && named(people, 'name', want.slice(4));
  const asked = !want ? null : named(D.wishes, 'name', want.replace(/^wish:/, '')), item = !want || /^(wish|who):/.test(want) ? null : named(D.items, 'n', want) || (!asked && D.items.find((i) => i.c !== 'taken' && (i.n + ' ' + i.scene).toLowerCase().includes(want)));
  if (person) show(null, null, true, person); else if (item) pick(item); else if (asked) show(asked, named(asked.all.filter((i) => !i.bare), 'n', part) || null);
  if (onJournal()) turn();
  // A reload, by hand or for a newer map, keeps the view; a link opened afresh still goes to what it names.
  const VIEW = 'ssmap-view';
  if (performance.getEntriesByType('navigation')[0]?.type === 'reload') try { const [lat, lng, zoom] = JSON.parse(sessionStorage.getItem(VIEW)); map.setView([lat, lng], zoom, { animate: false }); } catch { /* nothing kept */ }
  map.on('moveend', () => { const c = map.getCenter(); try { sessionStorage.setItem(VIEW, JSON.stringify([c.lat, c.lng, map.getZoom()])); } catch { /* not kept */ } });
  if (location.protocol === 'https:') {                     // hosted: reload when a newer map is up, the #target brings the route back
    let seen;
    const check = async () => {
      if (document.hidden || asking || (document.hasFocus() && document.activeElement === say)) return;   // not while the player is typing, or a session is starting
      const r = await fetch(location.pathname, { method: 'HEAD', cache: 'no-store' }).catch(() => null), tag = r && r.ok && r.headers.get('etag');
      if (tag && seen && tag !== seen) location.reload();
      if (tag) seen = tag;
    };
    check(); setInterval(check, 30000); document.addEventListener('visibilitychange', check);
  }
  globalThis.SSMAP = { openJournal, closeJournal, D, people, keeperOf, maskOf, map, pick, show, inside, badges: () => badges, items: D.items, fit };
})();
