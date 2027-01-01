// The first screen's scene: the visitor pays the invoices, the thief answers the call, and then he tries another
// company. Every figure and every time comes from `data` (scenes.py), which a test holds to what was recorded and
// measured. Nothing here decides anything.
const live = new WeakMap()
let reached = 0                                      // the last step seen: coming back to the tab opens on it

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
  const later = (ms, f) => now.timers.push(setTimeout(f, still() ? 0 : ms))
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches
  const euros = (n) => `€${Math.round(n).toLocaleString("en")}`
  const next = data.next, total = data.total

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

  function show(step, branch = step) {
    now.step = reached = step; now.timers.forEach(clearTimeout); now.timers = []
    root.dataset.step = branch; $(".wires").replaceChildren(); root.querySelectorAll(".dot").forEach((d) => d.remove())
    const beats = [...$(".beats").children]
    beats.forEach((b, i) => { b.className = i < step ? "past" : i === step ? "here" : "" })
    $(".beats").setAttribute("aria-label", `Step ${step + 1} of ${beats.length}`)
  }

  // a figure that runs from one value to another; `write` gets how far it is, from nothing to all of it
  function run(ms, after, write) {
    if (still()) { write(1); return }
    const steps = Math.round(ms / 40)
    for (let i = 0; i <= steps; i++) later(after + i * 40, () => write(1 - (1 - i / steps) ** 2))
  }

  // the email
  function email() {
    show(0); $(".call").className = "call"
    put(".when", `You pay the invoices at ${data.buyer}`)
    say(["This email just arrived.", "Do you pay it?"], `You know this supplier, and you owe it ${data.amount}.`,
        [["Yes, to the new account", "", () => answer(false)], ["First, I call to check", "main", () => answer(true)],
         ["Skip the story: try to fool it", "text", () => now.send("fool")]], data.replay)
  }

  // the call the thief answers, whether the visitor makes it or not
  function answer(calls) {
    show(1); const call = $(".call"); call.className = calls ? "call" : "call not-made"
    put(".when", calls ? `${data.decided}, your call` : data.decided)
    put(".c-who", "Calling…"); put(".c-number", `${data.call.number}, the number on file`); put(".c-says", `“${data.call.says}”`)
    const reveal = () => {
      call.classList.remove("rings"); call.classList.add("speaks", "is-thief"); put(".c-who", "The thief")
      put(".c-number", `${data.call.number}, on file since Monday`)
      say(calls ? ["The thief answered."] : [`On Thursday, ${data.amount} goes to a thief.`],
          calls ? `On Monday he got into your supplier's account and changed the phone number on file. On Thursday he gets ${data.amount}.`
                : "A call to the number on file would not have helped. On Monday he got into your supplier's account and changed the phone number on file.",
          [["Could anyone have known?", "main", clues]], data.fraud)
    }
    if (!calls || still()) { reveal(); return }
    say(["You call the number on file."], "The one in your own records, not one from the email.", [])
    call.classList.add("rings")
    later(1500, () => { call.classList.remove("rings"); call.classList.add("speaks"); put(".c-who", data.email.from) })
    later(3500, reveal)
  }

  function rows(where, lines) {
    $(where).replaceChildren(...lines.map(([at, text]) => {
      const li = document.createElement("li"), t = document.createElement("time"), s = document.createElement("span")
      t.textContent = at; s.textContent = text; li.append(t, s); return li
    }))
  }

  // each agent with a memory of its own
  function clues() {
    show(2); put(".when", `${data.decided}, the bank change`)
    put(".d-saw", `Knows ${data.silos.signals} signal: risk ${data.silos.risk}`); put(".d-end", `Bank change applied. ${data.amount} to the thief.`)
    put(".d-why", ""); put(".d-trace", "")
    say(["The clues were there.", "Nobody saw them together."],
        "An agent watches each system, but each one keeps its own memory. The one that changes the bank accounts knows only that the new account is abroad.",
        [["Let them share one memory", "main", share]])
  }

  // the same agents, one memory in Meko
  function share() {
    show(3); put(".when", `${data.decided}, the same bank change`)
    say(["Blocked.", "The thief gets €0."], "Same agents, same rules, one shared memory in Meko. Now the last one reads what the others saw, and it stops the change before the money leaves.",
        [["Share his pattern", "main", another], [data.honest.ask, "", honest]], data.caveat)
    run(1000, 700, (f) => put(".d-saw", `Knows ${Math.round(data.silos.signals + (data.meko.signals - data.silos.signals) * f)} signals: risk ${Math.round(data.silos.risk + (data.meko.risk - data.silos.risk) * f)}`))
    put(".d-end", "Bank change blocked. €0 to the thief.")
    put(".d-why", `${data.meko.own} are its own: ${data.meko.sees}.`); put(".d-trace", `${data.calls.save}: trace ${data.meko.trace}`)
    later(250, wires)
  }

  // the same call to an honest supplier, and how its bank change is released
  function honest() {
    const them = data.honest, call = $(".call")
    show(3, "honest"); call.className = "call rings"
    put(".when", them.when); put(".c-who", "Calling…"); put(".c-number", them.number); put(".c-says", `“${them.says}”`)
    say(them.call, them.why, [])
    later(1500, () => {
      call.className = "call speaks"; put(".c-who", data.email.from)
      say(them.call, them.why, [[them.release, "main", () => {
        call.className = "call speaks released"
        say(them.released, them.text, [["Back to the thief", "main", another]], them.caveat)
      }]])
    })
  }

  // the clues' way: from each agent into Meko, and from Meko to the agent that decides
  function wires() {
    const svg = $(".wires"); svg.replaceChildren()
    if (root.dataset.step !== "3") return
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
  const watcher = new ResizeObserver(() => { if (root.dataset.step === "3") wires() }); watcher.observe($(".board"))

  // the next company he tries: frozen before he asks for anything
  function another() {
    show(4); put(".when", next.when)
    say(["The next company", "was ready."],
        `He tries ${next.buyer}. Your pattern is already there, through Meko: it freezes the bank details ${next.hours} hours before he asks to change them.`,
        [[`And after ${total.attacks} attacks?`, "main", all]], next.caveat)
    const card = $(".next"), steps = [...card.querySelectorAll(".n-monday li")], freeze = $(".n-frozen"), gap = $(".n-gap")
    const middle = (el) => el.offsetTop + el.offsetHeight / 2
    card.classList.remove("frozen", "asked"); card.querySelector(".him")?.remove()
    card.querySelectorAll("li").forEach((li) => li.classList.remove("done"))
    const him = $(".faces .thief").cloneNode(true); him.setAttribute("class", "him"); him.querySelector("g").removeAttribute("clip-path"); card.append(him)
    him.style.top = `${middle(steps[0])}px`
    steps.forEach((li, i) => later(500 + i * 480, () => { him.style.top = `${middle(li)}px`; li.classList.add("done") }))
    const end = 500 + steps.length * 480
    later(end, () => { card.classList.add("frozen") })
    run(1100, end + 500, (f) => put(".n-gap b", `${Math.round(next.hours * f)} hours`))
    later(end + 1500, () => { card.classList.add("asked") })
  }

  // every attack we measured
  function all() {
    show(5); put(".when", total.when)
    say([`After ${total.attacks} attacks.`], total.text, [[total.ask, "main", reworded]], total.caveat)
    const card = $(".every"); grow(card)
    put(".every .alone em", euros(0)); put(".every .one em", euros(0))
    run(1300, 200, (f) => put(".every .alone em", euros(total.silos.euros * f)))
    run(500, 1500, (f) => put(".every .one em", euros(total.meko.euros * f)))
  }

  // the same scams in other words, and who still recognises them: what Meko adds
  function reworded() {
    show(6); put(".when", total.retold.when)
    say(total.retold.say, total.retold.text,
        [["Now try to fool it", "main", () => now.send("fool")], ["See the recorded run", "", () => { reached = 0; now.send("watch") }], ["Play again", "text", email]], total.retold.caveat)
    const card = $(".retold"); grow(card)
    card.querySelectorAll(".found em").forEach((em, k) => {
      const counted = (f) => { em.textContent = total.retold.engines[k].found.map((n) => Math.round(n * f)).join(" to ") }
      counted(0); run(700, 200 + k * 800, counted)
    })
  }

  // a card's bars or squares start again from nothing
  function grow(card) {
    card.classList.remove("grown"); void card.offsetWidth
    later(200, () => card.classList.add("grown"))
  }

  // what never changes: the email, what the two agents noted, the risk scale (0 to 20), the calls to Meko, the next
  // company's two days, the total and the thief's 56 emails
  for (const [name, risk] of [["--alone", data.silos.risk], ["--shared", data.meko.risk], ["--limit", data.blocks_at]]) root.style.setProperty(name, `${risk * 5}%`)
  root.style.setProperty("--part", `${100 * total.meko.euros / total.silos.euros}%`)
  $(".beats").append(...[email, answer, clues, share, another, all, reworded].map(() => document.createElement("i")))
  put(".c-done span", data.honest.done)
  put(".fact b", data.fact[0]); put(".fact span", data.fact[1])
  put(".gauge em", `blocks at ${data.blocks_at}`)
  put(".m-when", data.email.when); put(".m-subject", data.email.subject); put(".m-due", data.email.due)
  $(".m-from").textContent = data.email.from
  const small = document.createElement("small"); small.textContent = data.email.address; $(".m-from").append(small)
  const [before, asks, after] = data.email.body, mark = document.createElement("mark"); mark.textContent = asks
  $(".m-body").replaceChildren(before, mark, after)
  rows(".portal ul", data.portal); rows(".inbox ul", data.inbox)
  put(".portal .tag", `${data.calls.write} × ${data.portal_signals}`); put(".inbox .tag", `${data.calls.write} × ${data.inbox_signals}`)
  put(".hub .tag", `${data.calls.read}: ${data.meko.signals} signals`)
  put(".n-buyer", next.buyer); put(".n-about", next.about); rows(".n-monday", next.monday); rows(".n-tuesday", next.tuesday)
  put(".n-frozen b", next.frozen); put(".n-frozen span", next.why); put(".n-gap b", `${next.hours} hours`)
  put(".every .s-title", total.title); put(".every .alone span", `${total.silos.stopped} stopped`); put(".every .one span", `${total.meko.stopped} stopped`)
  put(".retold .s-title", total.retold.title)
  total.retold.engines.forEach(({ name, found, rest }, k) => {
    const row = document.createElement("div"), cells = document.createElement("div")
    row.className = name === "Meko" ? "found meko" : "found"; cells.className = "cells"
    row.innerHTML = "<p><b></b><em></em></p><span></span>"
    row.querySelector("b").textContent = name; row.querySelector("span").textContent = rest
    for (let n = 0; n < total.retold.emails; n++) {        // found, found only with its other setting, missed
      const cell = document.createElement("i")
      cell.className = n < found[0] ? "" : n < found.at(-1) ? "half" : "no"; cell.style.transitionDelay = `${k * 800 + n * 12}ms`
      cells.append(cell)
    }
    row.querySelector("p").after(cells); $(".retold").append(row)
  })
  ;([email, email, clues, share, another, all, reworded][reached])()
  return () => { now.timers.forEach(clearTimeout); watcher.disconnect(); live.delete(parentElement) }
}
