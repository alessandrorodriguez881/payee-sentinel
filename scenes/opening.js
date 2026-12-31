// The first screen's scene: the visitor pays the invoices, and the thief answers the call. Every figure and every time
// comes from `data` (opening.py), which a test holds to the recorded run. Nothing here decides anything.
const live = new WeakMap()

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const root = parentElement.querySelector(".ps")
  if (!root || !data) return
  const $ = (s) => root.querySelector(s)
  const now = live.get(parentElement) ?? { step: 0, timers: [] }
  now.send = (where) => setTriggerValue("go", where)
  if (live.has(parentElement)) return                 // the page ran again: the visitor stays where they were
  live.set(parentElement, now)

  const put = (s, text) => { $(s).textContent = text }
  const later = (ms, f) => now.timers.push(setTimeout(f, ms))
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches

  function say(title, text, buttons, note = "") {
    $(".h").replaceChildren(...title.map((line) => { const s = document.createElement("span"); s.textContent = line; return s }))
    put(".p", text); put(".note", note)
    const words = $(".words"); words.classList.remove("in"); void words.offsetWidth; words.classList.add("in")
    const row = $(".go"); row.replaceChildren()
    for (const [label, kind, act] of buttons) {
      const b = document.createElement("button")
      b.type = "button"; b.textContent = label; b.className = kind; b.onclick = act; row.append(b)
    }
  }

  function show(step) {
    now.step = step; now.timers.forEach(clearTimeout); now.timers = []
    root.dataset.step = step; $(".wires").replaceChildren(); root.querySelectorAll(".dot").forEach((d) => d.remove())
  }

  // 0: the email
  function email() {
    show(0); $(".call").className = "call"
    put(".when", `You pay the invoices at ${data.buyer}`)
    say(["This email just arrived.", "Do you pay it?"], `You know this supplier, and you owe it ${data.amount}.`,
        [["Yes, to the new account", "", () => answer(false)], ["First, I call to check", "main", () => answer(true)]], data.replay)
  }

  // 1: the call the thief answers, whether the visitor makes it or not
  function answer(calls) {
    show(1); const call = $(".call"); call.className = "call"
    put(".when", calls ? `${data.decided}, your call` : data.decided)
    put(".c-who", "Calling…"); put(".c-number", `${data.call.number}, the number on file`); put(".c-says", `“${data.call.says}”`)
    const reveal = () => {
      call.classList.remove("rings"); call.classList.add("speaks", "is-thief"); put(".c-who", "The thief")
      put(".c-number", `${data.call.number}, on file since Monday`)
      say(calls ? ["The thief answered."] : [`On Thursday, ${data.amount} goes to a thief.`],
          calls ? `On Monday he got into your supplier's account and changed the phone number on file. On Thursday he gets ${data.amount}.`
                : "A call would not have helped. On Monday he got into your supplier's account and changed the phone number on file.",
          [["Could anyone have known?", "main", clues]])
    }
    if (!calls || still()) { reveal(); return }
    say(["You call the number on file."], "That is what most companies do.", [])
    call.classList.add("rings")
    later(1500, () => { call.classList.remove("rings"); call.classList.add("speaks"); put(".c-who", data.email.from) })
    later(3500, reveal)
  }

  function rows(where, lines) {
    const list = $(where); list.replaceChildren()
    for (const [at, text] of lines) {
      const li = document.createElement("li"), t = document.createElement("time"), s = document.createElement("span")
      t.textContent = at; s.textContent = text; li.append(t, s); list.append(li)
    }
  }

  // 2: each agent with a memory of its own
  function clues() {
    show(2); put(".when", `${data.decided}, the bank change`)
    put(".d-saw", `Knows ${data.silos.signals} signal: risk ${data.silos.risk}`); put(".d-end", `Bank change applied. ${data.amount} to the thief.`)
    say(["The clues were there.", "Nobody saw them together."],
        `An agent watches each system, but each one keeps its own memory. The one that changes the bank accounts knows only that the new account is abroad.`,
        [["Let them share one memory", "main", share]])
  }

  // 3: the same agents, one memory in Meko
  function share() {
    show(3); put(".when", `${data.decided}, the same bank change`)
    say(["Blocked.", "The thief gets €0."], `Same agents, same rules, one shared memory in Meko. Now it knows all ${data.meko.signals} signals, and it stops the change before the money leaves.`,
        [["See it in the recorded run", "main", () => now.send("watch")], ["Now try to fool it", "", () => now.send("fool")], ["Play again", "text", email]], data.caveat)
    count(data.silos.signals, data.meko.signals, data.silos.risk, data.meko.risk)
    put(".d-end", "Bank change blocked. €0 to the thief.")
    later(still() ? 0 : 250, wires)
  }

  function count(a, b, c, d) {
    const steps = still() ? 1 : 24, t0 = 500
    for (let i = 1; i <= steps; i++) later(still() ? 0 : t0 + i * 45, () => {
      const f = i / steps; put(".d-saw", `Knows ${Math.round(a + (b - a) * f)} signals${i < steps ? "" : `, ${data.meko.own} of its own`}: risk ${Math.round(c + (d - c) * f)}`)
    })
  }

  // the clues' way: from each agent into Meko, and from Meko to the agent that decides
  function wires() {
    const svg = $(".wires"); svg.replaceChildren()
    if (now.step !== 3) return
    const o = $(".board").getBoundingClientRect(), hub = $(".hub").getBoundingClientRect(), end = $(".decides").getBoundingClientRect()
    const x = hub.left + hub.width / 2 - o.left, y = hub.top - o.top, below = hub.bottom - o.top
    root.querySelectorAll(".dot").forEach((q) => q.remove())
    const draw = (d, delay, dots = 0) => {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); svg.append(p)
      const n = p.getTotalLength(); p.style.strokeDasharray = n
      if (!still()) p.animate([{ strokeDashoffset: n }, { strokeDashoffset: 0 }], { duration: 420, delay, easing: "ease-in-out", fill: "backwards" })
      for (let k = 0; k < dots && !still(); k++) {              // one dot for each signal
        const q = document.createElement("i"); q.className = "dot"; q.style.offsetPath = `path("${d}")`; $(".board").append(q)
        q.animate([{ offsetDistance: "0%", opacity: 1 }, { offsetDistance: "100%", opacity: 1 }], { duration: 620, delay: delay + 200 + k * 130, easing: "ease-in" })
      }
    }
    const one = $(".portal").getBoundingClientRect().left === $(".inbox").getBoundingClientRect().left    // one column
    for (const [i, s] of one ? [[1, ".inbox"]] : [[0, ".portal"], [1, ".inbox"]]) {
      const r = $(s).getBoundingClientRect(), x0 = r.left + r.width / 2 - o.left, y0 = r.bottom - o.top
      const x1 = x + (i ? 1 : -1) * Math.min(56, hub.width * .24)
      draw(`M${x0} ${y0} C${x0} ${(y0 + y) / 2 + 6}, ${x1} ${(y0 + y) / 2 - 6}, ${x1} ${y}`, i * 160, (i ? data.inbox_signals : 0) + (one || !i ? data.portal_signals : 0))
    }
    draw(`M${x} ${below} L${x} ${end.top - o.top}`, 620, 3)
  }
  const watcher = new ResizeObserver(() => { if (now.step === 3) wires() }); watcher.observe($(".board"))

  // what never changes: the email, what the two agents noted, and the risk scale, 0 to 20
  for (const [name, risk] of [["--alone", data.silos.risk], ["--shared", data.meko.risk], ["--limit", data.blocks_at]]) root.style.setProperty(name, `${risk * 5}%`)
  put(".gauge em", `blocks at ${data.blocks_at}`)
  put(".m-when", data.email.when); put(".m-subject", data.email.subject); put(".m-due", data.email.due)
  $(".m-from").textContent = data.email.from
  const small = document.createElement("small"); small.textContent = data.email.address; $(".m-from").append(small)
  const [before, asks, after] = data.email.body, mark = document.createElement("mark"); mark.textContent = asks
  $(".m-body").replaceChildren(before, mark, after)
  rows(".portal ul", data.portal); rows(".inbox ul", data.inbox)
  put(".portal .tag", `${data.portal_signals} signals`); put(".inbox .tag", `${data.inbox_signals} signals`)
  email()
  return () => { now.timers.forEach(clearTimeout); watcher.disconnect(); live.delete(parentElement) }
}
