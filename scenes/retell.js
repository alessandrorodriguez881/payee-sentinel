// The game's scene: a scam the agents know, told again in other words, and what three engines made of it on 18 Dec, email
// by email. Every count on it is made here from `data` (scenes.py: round 20's files), as the visitor sends the emails.
const live = new WeakMap()

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const root = parentElement.querySelector(".ps")
  if (!root || !data) return
  const now = live.get(parentElement) ?? { label: "scam", at: data.first, scam: data.first, english: false, sent: new Set(), timers: [] }
  now.ask = (id) => setTriggerValue("money", id)
  if (live.has(parentElement)) return                 // the page ran again: the visitor stays where they were
  live.set(parentElement, now)

  const $ = (s) => root.querySelector(s), put = (s, text) => { $(s).textContent = text }
  const make = (tag, cls, ...inside) => { const e = document.createElement(tag); e.className = cls; e.append(...inside); return e }
  const press = (cls, text, act) => { const b = make("button", cls, text); b.type = "button"; b.onclick = act; return b }
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches
  const emails = Object.fromEntries(data.emails.map((e) => [e.id, e])), cases = Object.fromEntries(data.cases.map((c) => [c.id, c]))
  const all = (label) => data.emails.filter((e) => cases[e.case].label === label).map((e) => e.id)
  const honest = () => now.label === "legitimate"
  const upper = (s) => s[0].toUpperCase() + s.slice(1), join = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} and ${l.at(-1)}` : l[0])
  // how many of some emails an engine flags: as set before the test and, for keyword search, with its other setting
  const flags = (key, some) => [0, 1].map((k) => some.filter((id) => emails[id][key].flagged[k]).length)
  const range = (pair) => (pair[0] === pair[1] ? `${pair[0]}` : `${Math.min(...pair)} to ${Math.max(...pair)}`)

  function say(title, text, buttons) {
    $(".h").replaceChildren(...title.map((line) => make("span", "", `${line} `))); put(".p", text)
    const words = $(".words"); words.classList.remove("in"); void words.offsetWidth; words.classList.add("in"); offer(buttons)
  }
  const offer = (buttons) => $(".go").replaceChildren(...buttons.map(([text, cls, act]) => press(cls, text, act)))
  const sending = () => { const rest = [`Send all ${all(now.label).length}`, now.sent.has(now.at) ? "main" : "", every]
    offer(now.sent.has(now.at) ? [rest] : [["Send this one", "main", one], rest]) }

  // the email on the table, and what each engine said of it once it is sent
  function letter(id, english = false) {
    now.at = id; now.english = english; if (!honest()) now.scam = id
    const e = emails[id], c = cases[e.case], shown = english ? c : e, language = data.languages[e.lang]
    put(".l-who", english ? "In English, as the agents remember it" : `${honest() ? "An honest supplier" : "The thief"} writes in ${language}`)
    put(".flip", english ? `Back to ${language}` : "Read it in English"); put(".l-subject", shown.subject); put(".l-body", shown.body); fold(true)
    $(".which select").value = e.case
    for (const b of root.querySelectorAll(".langs button")) b.setAttribute("aria-pressed", b.dataset.lang === e.lang)
    for (const cell of root.querySelectorAll(".cells button")) cell.classList.toggle("sel", cell.dataset.id === id)
    verdicts(); if (now.sent.size < all(now.label).length) sending()
  }

  // a long email shows its start, with a button for the rest: a box that scrolls would keep the mouse wheel for itself
  function fold(shut) {
    const box = $(".letter"), body = $(".l-body"); box.classList.toggle("open", !shut)
    box.classList.toggle("long", !shut || body.scrollHeight > body.clientHeight + 4); put(".more", shut ? "Read it all" : "Show less")
  }

  // each engine's answer to the email on the table: a question until it is sent, then a tick or a cross and its words
  const DRAWN = { tick: "M17 54 41 77 84 25", cross: "M25 25 75 75M75 25 25 75" }
  function verdicts() {
    for (const { key } of data.engines) {
      const v = emails[now.at][key], near = cases[v.closest], box = $(`.${key} .says`), mark = $(`.${key} .mark`), wrong = v.flagged[0] === honest()
      if (!now.sent.has(now.at)) { box.replaceChildren(); mark.className = "mark"; mark.textContent = "?"; continue }
      box.classList.toggle("wrong", wrong); mark.className = `mark ${wrong ? "cross" : "tick"}`
      mark.innerHTML = `<svg viewBox="0 0 100 100"><path d="${DRAWN[wrong ? "cross" : "tick"]}"/></svg>`
      const other = honest() ? (v.flagged[1] ? "raises a false alarm" : "lets it through") : (v.flagged[1] ? "finds it" : "misses it")
      const why = v.flagged[0] !== v.flagged[1] ? `With its other setting, it ${other}.` : near.label === "legitimate" ? "Closest memory: an honest change."
        : near.id === emails[now.at].case ? "Closest memory: this same scam." : "Closest memory: a scam."
      box.replaceChildren(honest() ? (v.flagged[0] ? "False alarm" : "Lets it through") : (v.flagged[0] ? "Recognises it" : "Misses it"), make("small", "", why))
    }
  }

  function counts() {
    const ids = all(now.label), some = ids.filter((id) => now.sent.has(id))
    root.classList.toggle("single", !now.grid)          // one large mark per engine, and the squares once all are sent
    for (const { key } of data.engines) {
      const got = flags(key, some)                      // the other setting too, once every email is sent
      put(`.${key} .n`, !now.grid ? "–" : some.length < ids.length ? `${got[0]}` : range(got))
      put(`.${key} .of`, now.grid ? (honest() ? `false alarms in ${some.length}` : `of ${some.length} recognised`) : some.length > 1 ? `${got[0]} of ${some.length} recognised` : "")
    }
  }

  function send(some) {
    for (const id of some) {
      now.sent.add(id)
      for (const { key } of data.engines) {
        const cell = $(`.${key} [data-id="${id}"]`), [first, other] = emails[id][key].flagged
        cell.classList.add(first !== other ? "half" : first ? (honest() ? "bad" : "good") : (honest() ? "calm" : "bad"))
        if (!still()) cell.animate([{ transform: "scale(1.5)" }, { transform: "none" }], { duration: 260, easing: "ease-out" })
      }
    }
    counts(); verdicts()
  }

  // in one column the grids are under the buttons: the page moves what it takes to show them
  function look() {
    const one = $(".say").getBoundingClientRect().left === $(".engines").getBoundingClientRect().left
    if (one) $(".columns").scrollIntoView({ block: "nearest", behavior: still() ? "auto" : "smooth" })
  }

  function one() {
    now.grid = all(now.label).every((id) => id === now.at || now.sent.has(id))
    send([now.at]); look()
    if (!still() && !now.grid) for (const mark of root.querySelectorAll(".mark")) mark.animate([{ transform: "scale(1.6)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 280, easing: "ease-out" })
    const wrong = data.engines.filter(({ key }) => emails[now.at][key].flagged[0] === honest()), s = wrong.length === 1 ? "s" : ""
    const right = wrong.length && !wrong.some((x) => x.key === "meko") ? ` Meko ${honest() ? "lets it through" : "recognises it"}.` : ""
    put(".p", !wrong.length ? (honest() ? "Nobody raises a false alarm." : "All three recognise it.") : `${upper(join(wrong.map((x) => x.the)))} ${honest() ? `raise${s} a false alarm` : `miss${s && "es"} it`}.${right}`)
    if (all(now.label).every((id) => now.sent.has(id))) done(); else sending()
  }

  function every() {
    const rest = all(now.label).filter((id) => !now.sent.has(id)); offer([]); now.grid = true; counts()
    if (still()) { send(rest); done(); return }
    rest.forEach((id, i) => now.timers.push(setTimeout(() => send([id]), i * 28)))
    now.timers.push(setTimeout(done, rest.length * 28 + 300))
  }

  // the visitor's own email, in the tab's first part when the demo has its own Meko key
  const write = () => {
    document.querySelector('.st-key-play_parts [role="tab"]')?.click()
    setTimeout(() => document.querySelector(".st-key-play_parts")?.scrollIntoView({ block: "start", behavior: still() ? "auto" : "smooth" }), 80)
  }

  function done() {
    const ids = all(now.label), n = ids.length, got = Object.fromEntries(data.engines.map(({ key }) => [key, flags(key, ids)]))
    const missed = (key) => range(got[key].map((k) => n - k)), again = ["Start again", "text", () => begin("scam")]
    if (honest()) say([got.meko[0] ? `Meko stops ${got.meko[0]} of the ${n}.` : `Meko lets all ${n} through.`],
      `${got.meko[0] ? "" : "No false alarm by the email alone. "}The vector table raises ${range(got.vectors)}, and keyword search ${range(got.keywords)}, depending on its setting.`,
      [...(data.own ? [["Write your own: Meko answers", "main", write]] : []), ["Who pays the thief?", data.own ? "" : "main", () => now.ask(now.scam)], again])
    else say([got.meko[0] === n ? `Meko recognises all ${n}.` : `Meko recognises ${got.meko[0]} of ${n}.`],
      `The vector table misses ${missed("vectors")}, and keyword search ${missed("keywords")}, depending on its setting. Press any square to read its email.`,
      [[`Now ${all("legitimate").length} honest emails`, "main", () => { begin("legitimate"); offer([]); now.timers.push(setTimeout(every, still() ? 0 : 1100)) }], ["Who pays the thief?", "", () => now.ask(now.scam)], again])
    look()
  }

  function begin(label) {
    now.timers.forEach(clearTimeout); now.timers = []; now.label = label; now.grid = false; now.sent.clear(); root.classList.toggle("honest", honest())
    const own = data.cases.filter((c) => c.label === label), languages = Object.keys(data.languages).length
    put(".which span", honest() ? "The honest reason to change bank" : "The scam the agents already know")
    $(".which select").replaceChildren(...own.map((c) => { const o = make("option", "", upper(c.kind)); o.value = c.id; return o }))
    for (const { key } of data.engines) $(`.${key} .cells`).replaceChildren(...all(label).map((id) => {
      const b = press("", "", () => letter(id)); b.dataset.id = id; b.title = `${upper(cases[emails[id].case].kind)}, in ${data.languages[emails[id].lang]}`; b.setAttribute("aria-label", b.title); return b }))
    $(".legend").replaceChildren(...(honest() ? [["calm", "lets it through"], ["bad", "false alarm"]] : [["good", "recognises it"], ["bad", "misses it"]]).concat([["half", "depends on its setting"]])
      .map(([cls, text]) => make("li", "", make("i", cls), text)))
    say(honest() ? ["Now the honest ones.", "Who raises a false alarm?"] : ["Tell it in other words.", "Who still recognises it?"],
        honest() ? `${own.length} honest reasons to change bank, each told again in ${languages} languages.` : `The agents remember ${own.length} scams. Another AI told each one again in ${languages} languages.`, [])
    counts(); letter(honest() ? data.first_honest : data.first)
  }

  $(".columns").replaceChildren(...data.engines.map(({ key, name }) =>
    make("section", `engine ${key}`, make("h3", "", name), make("div", "mark"), make("p", "n"), make("p", "of"),
      make("div", "heads", ...Object.keys(data.languages).map((lang) => make("span", "", lang))), make("div", "cells"), make("p", "says"))))
  $(".langs").replaceChildren(...Object.entries(data.languages).map(([lang, name]) => {
    const b = press("", name, () => letter(`${emails[now.at].case}-${lang}`)); b.dataset.lang = lang; return b }))
  $(".which select").onchange = (e) => letter(`${e.target.value}-${emails[now.at].lang}`)
  $(".flip").onclick = () => letter(now.at, !now.english); $(".more").onclick = () => fold($(".letter").classList.contains("open"))
  put(".note", data.note); begin("scam")
  // drawn while its tab was closed, the email had no height yet: whether it needs «Read it all» is settled when it has one
  const watcher = new ResizeObserver(() => { if (!$(".letter").classList.contains("open")) fold(true) }); watcher.observe($(".l-body"))
  return () => { now.timers.forEach(clearTimeout); watcher.disconnect(); live.delete(parentElement) }
}
