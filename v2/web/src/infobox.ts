// A landmark's box (the owner, 4 Dec 2026: "on famous and historical buildings and monument. I want a box to be open
// on top right with information, website, picture and other good stuff (don't over do it) also on click the cutway
// should be visible"). A tap on a landmark's pin, its building or near its place opens it at the top right: its
// photographs with their credits, its name and local name, where it is, a short text, a few facts, how to visit,
// and links to its website and its Wikipedia page. The release's info.json holds them (layers/stages.py
// landmark_info); the viewer opens the landmark's cutaway with it, when it has one.

export interface Photo { file: string; caption?: string; author?: string; licence?: string; licence_url?: string; source?: string }
export interface Info {
  name: string; local: string; category: string; quarter: string; about: string; facts: string[]; visiting: string;
  wikipedia: string; website?: string; wikidata?: string; photos: Photo[];
}

export const PICK_PX = 48;          // a tap this near (CSS px) to a landmark's place picks it
export const FACTS = 4;             // facts shown at most

/** The landmark a tap at (x, y) picks: the nearest of `places` (slug, screen x, y) within PICK_PX, or null. */
export function pick(x: number, y: number, places: { slug: string; x: number; y: number }[], within = PICK_PX): string | null {
  let best: string | null = null, bd = within;
  for (const p of places) {
    const d = Math.hypot(p.x - x, p.y - y);
    if (d <= bd) { bd = d; best = p.slug; }
  }
  return best;
}

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, text?: string): HTMLElementTagNameMap[K] => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
};

/** A link that opens in a new tab, to an http(s) address only. */
function link(href: string, text: string): HTMLAnchorElement | null {
  if (!/^https?:\/\//.test(href)) return null;
  const a = el("a", "", text);
  a.href = href; a.target = "_blank"; a.rel = "noopener";
  return a;
}

/** Fill the box `box` with a landmark's info; `url(file)` gives a photograph's address; `onClose` when closed. */
export function render(box: HTMLElement, info: Info, url: (file: string) => string, onClose: () => void, cutaway: boolean) {
  box.replaceChildren();
  const close = el("button", "x", "×");
  close.type = "button"; close.setAttribute("aria-label", "Close"); close.addEventListener("click", onClose);
  box.appendChild(close);
  if (info.photos.length) {
    let i = 0;
    const fig = box.appendChild(el("figure"));
    const img = fig.appendChild(el("img"));
    const cap = fig.appendChild(el("figcaption"));
    const show = () => {
      const p = info.photos[i];
      img.src = url(p.file); img.alt = p.caption ?? info.name;
      cap.replaceChildren(document.createTextNode(p.caption ? `${p.caption}. ` : ""));
      const who = [p.author, p.licence].filter(Boolean).join(", ");
      const src = p.source ? link(p.source, who || "source") : null;
      cap.append(src ?? document.createTextNode(who));
    };
    if (info.photos.length > 1) {
      for (const [d, t] of [[-1, "‹"], [1, "›"]] as const) {
        const b = fig.appendChild(el("button", d < 0 ? "prev" : "next", t));
        b.type = "button"; b.setAttribute("aria-label", d < 0 ? "Previous photograph" : "Next photograph");
        b.addEventListener("click", () => { i = (i + d + info.photos.length) % info.photos.length; show(); });
      }
    }
    show();
  }
  box.appendChild(el("h2", "", info.name));
  const sub = [info.local && info.local !== info.name ? info.local : "", info.quarter].filter(Boolean).join(" · ");
  if (sub) box.appendChild(el("p", "sub", sub));
  if (cutaway) box.appendChild(el("p", "cut", "Shown cut open on the map."));
  if (info.about) box.appendChild(el("p", "about", info.about));
  if (info.facts.length) {
    const ul = box.appendChild(el("ul", "facts"));
    for (const f of info.facts.slice(0, FACTS)) ul.appendChild(el("li", "", f));
  }
  if (info.visiting) box.appendChild(el("p", "visit", info.visiting));
  const links = el("p", "links");
  for (const a of [info.website ? link(info.website, "Website") : null, info.wikipedia ? link(info.wikipedia, "Wikipedia") : null]) if (a) links.appendChild(a);
  if (links.childNodes.length) box.appendChild(links);
  box.hidden = false;
}
