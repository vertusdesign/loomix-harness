"""Self-contained, read-only acceptance report. All external strings are text."""
from base64 import b64encode
from hashlib import sha256
from html import escape


STATES = {
    "INTAKE": "Збираємо факти", "STALE": "Докази застаріли", "BLOCKED": "Роботу призупинено",
    "EVIDENCE_COMPLETE": "Факти зібрано", "PLAN_APPROVED": "План погоджено",
    "IMPLEMENTING": "Версія на перевірці", "DUAL_REVIEW": "Незалежний розгляд",
    "REVIEWED": "Розгляд завершено",
}
NEXT = {
    "e1": "Звірте вимоги, джерела й очікувані результати.",
    "i1": "Звірте отриманий пакет із місцевими вимогами.",
    "w1": "Перегляньте рішення та межі роботи виконавців.",
    "plan": "Перевірте склад проєкту та перелік обов’язкових перевірок.",
    "design --record": "Звірте спостереження за інтерфейсом і зафіксуйте їх для поточної версії.",
    "resolve": "Опрацюйте відкриті зауваження.",
    "implement": "Завершіть зміни й усуньте прогалини в доказах.",
    "test then checkpoint": "Перевірте поведінку й зафіксуйте перший прохід.",
    "qualify": "Запустіть повну перевірку погодженої версії.",
    "review": "Отримайте незалежні висновки для цієї версії.",
    "seal": "Зафіксуйте перевірений результат.",
    "handoff": "Підготуйте пакет для передачі.",
    "resume": "Усуньте причину паузи й відновіть роботу.",
    "orca reconcile": "Звірте результат запуску в Orca. Не надсилайте запит удруге.",
}
LABELS = {"pass": "Підтверджено", "wait": "Очікує", "warn": "Є зауваження",
          "stale": "Застаріло", "skip": "Не застосовується"}
ROLES = {"technical": "Технічний розгляд", "product": "Продуктовий розгляд",
         "legacy": "Незалежний розгляд"}
PHASES = {"brief": "Завдання", "discovery": "Дослідження", "structure": "Структура",
          "wireframes": "Схеми екранів", "language": "Візуальна мова", "build": "Реалізація",
          "system": "Система", "responsive": "Адаптивність", "motion": "Рух", "handoff": "Передача"}


def esc(value):
    return escape(str(value if value is not None else "—"))


def obj(v):
    return v if isinstance(v, dict) else {}


def items(v):
    return v if isinstance(v, list) else []


def badge(key, label=None):
    return f'<span class="pill {key}">{esc(label or LABELS[key])}</span>'


def section(title, content):
    return f'<section><h2>{esc(title)}</h2>{content}</section>'


def facts(pairs):
    return "<dl>" + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in pairs
                            if v is not None) + "</dl>"


def table(title, headings, rows, states=None):
    """Trusted headers and markup; row keys are static status names."""
    if not rows:
        return ""
    columns = "".join(f'<th scope="col">{h}</th>' for h in headings)
    body = ""
    for key, cells in rows:
        body += f'<tr data-state="{key}">' + "".join(
            f'<td data-title="{h}">{value}</td>' for h, value in zip(headings, cells)) + "</tr>"
    options = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in (states or LABELS).items()
                      if any(r[0] == k for r in rows))
    controls = f"""<div class="filters" hidden>
    <input type="search" aria-label="Пошук · {title}" placeholder="Пошук у таблиці">
    <select aria-label="Стан · {title}"><option value="">Усі стани</option>{options}</select>
    <button type="button">Скинути</button></div>"""
    css = "matrix screens" if states else "matrix"
    return f"""<section class="{css}"><div class="bar"><h2>{title}
    <small aria-live="polite">{len(rows)}</small></h2>{controls}</div>
    <table aria-label="{title}"><thead><tr>{columns}</tr></thead><tbody>{body}</tbody></table>
    <p class="none" hidden>Збігів немає. Змініть пошук або скиньте фільтри.</p></section>"""


def sessions(wf):
    active = obj(wf.get("relay"))
    if not active:
        return ""
    roles = dict(ROLES, worker="Виконання", planner="Планування", advisor="Технічна оцінка")
    labels = {"active": "Поточний виконавець", "past": "Попередній виконавець",
              "unknown": "Запуск не підтверджено", "member": "Учасник", "stopped": "Зупинено"}
    rows = []
    for member in map(obj, items(active.get("members"))):
        key = str(member.get("session", ""))
        dispatch = obj(obj(active.get("dispatches")).get(key))
        state = "member"
        if member.get("role") == "worker":
            state = "active" if key == obj(active.get("owner")).get("session") else "past"
        if dispatch.get("status") in ("unknown", "stopped"):
            state = dispatch["status"]
        rows.append((state, [
            f'<b>{esc(key)}</b><strong>{esc(roles.get(str(member.get("role"))))}</strong>',
            f'{esc(member.get("provider"))}<small>{esc(member.get("agent"))}</small>',
            f'<code>{esc(member.get("model"))}</code>', esc(labels[state])]))
    return table("Сеанси й моделі", ("Сеанс і роль", "Провайдер і CLI", "Модель", "Участь"), rows, labels)


def requirements(p, wf, proof):
    rows = []
    issues = obj(wf.get("issues"))
    flagged = {str(v.get("requirement")) for v in map(obj, issues.values())
               if v.get("status") != "resolved"}
    stale = wf.get("state") == "STALE"
    for r in map(obj, items(wf.get("requirements"))):
        key, check = str(r.get("id", "—")), str(r.get("check", "—"))
        result = obj(proof.get("checks")).get(check) or obj(proof.get("models")).get(check)
        state = "stale" if stale else "warn" if key in flagged else "pass" if result else "wait"
        rows.append((state, [f'<b>{esc(key)}</b><strong>{esc(r.get("text"))}</strong>'
                             f'<small>{esc(r.get("source"))}</small>', esc(r.get("expect")),
                             f'<code>{esc(check)}</code>', badge(state)]))
    if rows:
        return table("Вимоги", ("Вимога і джерело", "Очікуваний результат", "Перевірка", "Стан"), rows)
    for name in items(p.get("obligations")):
        state = "warn" if name in p.get("missing", []) else "pass" if proof else "wait"
        rows.append((state, [esc(name), badge(state)]))
    return table("Обов’язкові перевірки", ("Вимога", "Стан"), rows)


def stages(task, wf, proof):
    if not (task or wf):
        return ""
    state = wf.get("state")
    known = bool(task.get("E1")) or state == "EVIDENCE_COMPLETE"
    recipient = wf.get("recipient", bool(task.get("I1")) if task else None)
    marks = [("E1", "Факти", known), ("I1", "Вхідний пакет", task.get("I1") or
             (known and recipient and wf.get("next") == "w1")),
             ("W1", "План", task.get("W1")), ("W2", "Результат", bool(proof))]
    blocks = ""
    for name, label, done in marks:
        key = "pass" if done else "wait"
        if state == "STALE":
            key = "stale"
            if name == "E1" and wf.get("next") == "w1":
                key = "pass"
        if name == "I1" and recipient is False:
            key = "skip"
        blocks += f'<li><b>{name}</b>{label}<div>{badge(key)}</div></li>'
    return f'<ol aria-label="Етапи">{blocks}</ol>'


def evidence(p, task, wf, proof):
    rows = []
    for kind in ("checks", "models"):
        for label in items(p.get(kind)):
            match = obj(obj(proof.get(kind)).get(label))
            result = "Немає підтвердженого результату"
            if match and kind == "checks":
                result = "Успішно " + esc(match.get("passed")) + " · Помилок " + esc(match.get("failed"))
                result += " · Пропущено " + esc(match.get("skipped"))
            elif match:
                result = " · ".join(f"{title} {esc(match.get(k))}" for title, k in
                                    (("Станів", "states"), ("Переходів", "edges"), ("Пар", "pairs"),
                                     ("Маршрутів", "routes"), ("Кроків", "steps")))
            key = "pass" if match else "wait"
            rows.append((key, [f"<code>{esc(label)}</code>", result, badge(key)]))
    out = table("Перевірки та моделі", ("Назва", "Результат", "Стан"), rows)
    comments = ""
    for key, issue in obj(wf.get("issues")).items():
        item = obj(issue)
        resolved = item.get("status") == "resolved"
        mark = badge("pass", "Усунено") if resolved else badge("warn", "Відкрито")
        comments += (f'<article>{mark} <b>{esc(key)} · {esc(item.get("requirement"))}</b>'
                     f'<p>{esc(item.get("reason"))}</p>')
        if item.get("decision"):
            comments += f'<p>Рішення · {esc(item["decision"])}</p>'
        comments += "</article>"
    review = obj(proof.get("review"))
    if "reviewer" in review:
        review = {"legacy": review}
    for role, entry in review.items():
        item = obj(entry)
        comments += (f'<article><b>{esc(ROLES.get(role, role))}</b> · {esc(item.get("reviewer"))}'
                     f'<p>{esc(item.get("finding"))}</p></article>')
    pending = items(wf.get("pending"))
    if pending:
        comments += "<p>Очікуємо висновок · " + ", ".join(esc(ROLES.get(r, r)) for r in pending) + "</p>"
    if comments:
        out += section("Зауваження та висновки", comments)
    records = [("Версія", p.get("candidate")), ("Запуск", proof.get("run")),
               ("Печатка", proof.get("seal")), ("Файлів", p.get("files")),
               ("Профілі", ", ".join(items(p.get("profiles"))) or None)]
    records.extend((k, task.get(k)) for k in ("E1", "I1", "W1"))
    observation = obj((obj(task.get("design")) or obj(p.get("design"))).get("observation"))
    records.extend([("Спостерігач", observation.get("observer")),
                    ("Середовище", observation.get("environment")),
                    ("Докази дизайну", observation.get("evidence"))])
    if task.get("two_pass"):
        records.append(("Перший прохід", obj(task.get("behavior")).get("candidate", "Очікує")))
    records.extend(("Змінено", path) for path in items(task.get("changed")))
    records.extend(obj(p.get("artifacts")).items())
    if p:
        out += '<details><summary>Докази й відбитки версії</summary>' + facts(records) + "</details>"
    return out


def design(d):
    if not d:
        return ""
    if "error" in d:
        return section("Дизайн", "Докази неповні. Звірте файли дизайну й повторіть перевірку.")
    ui, tokens = obj(d.get("ui")), obj(d.get("tokens"))
    counts = obj(obj(d.get("comments")).get("counts"))
    source = {"fixture": "Тестові дані", "browser": "Браузер", "native": "Застосунок"}
    panels = ""
    if ui:
        panels += section("Інтерфейс", facts([
            ("Джерело", source.get(ui.get("source"), ui.get("source"))), ("Екрани", ui.get("screens")),
            ("Стани", ui.get("states")), ("Ширина, px", " / ".join(map(str, items(ui.get("widths"))))),
            ("Спостереження", ui.get("observations"))]))
    if tokens:
        contrast = tokens.get("minimum_contrast_milli")
        pairs = [("Теми", tokens.get("themes")), ("Токени", tokens.get("tokens")),
                 ("Псевдоніми", tokens.get("aliases")), ("Перевірки контрасту", tokens.get("contrast_checks")),
                 ("Мін. контраст", f"{contrast / 1000:g} ∶ 1".replace(".", ",") if type(contrast) is int else None)]
        if tokens.get("migration_slots"):
            pairs.extend([("Зміни", tokens.get("migration_changes")),
                          ("Міграція", "Звірено" if tokens.get("migration_verified") else "Очікує")])
        panels += section("Токени", facts(pairs))
    if counts:
        panels += section("Коментарі", facts([("Очікують", counts.get("pending")),
                          ("У роботі", counts.get("working")), ("Закрито", counts.get("resolved"))]))
    if d.get("figmosha"):
        panels += section("Figma", facts([("Вузли", obj(d["figmosha"]).get("nodes"))]))
    dsf = obj(d.get("dsf"))
    if dsf:
        panels += section("DSF", facts([("Етапи", ", ".join(map(str, items(dsf.get("phases"))))),
                                       ("Критерії", dsf.get("criteria"))]))
    out = '<div class="cards">' + panels + "</div>"
    if d.get("phases"):
        out += section("Етапи дизайну з доказами", " · ".join(esc(v) for k, v in PHASES.items()
                                                               if k in d["phases"]))
    rows, states = [], {}
    for row in map(obj, items(ui.get("storyboard"))):
        steps = "<br>".join(f'{esc(k.get("id"))} → {esc(k.get("to"))}'
                             for k in map(obj, items(row.get("keys"))))
        state = str(row.get("state", "—"))
        key = states.setdefault(state, "s" + str(len(states)))
        rows.append((key, [esc(row.get("screen")), esc(state), steps]))
    return out + table("Стани екранів", ("Екран", "Стан", "Дії та переходи"), rows,
                       {value: key for key, value in states.items()})

CSS = """
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:#f4f6f7;color:#172c32;font:15px/1.5 "Segoe UI",system-ui,sans-serif;overflow-wrap:anywhere}
main,header{width:min(1120px,92%);margin:auto}
header,.bar,.filters,.brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header,.bar{justify-content:space-between}
header{padding:24px 0;color:#526673}
.brand{font-weight:650;color:#172c32;font-size:20px;letter-spacing:-.5px}
svg{width:32px;height:32px}
main{padding-bottom:48px}
section,details,.hero{padding:22px 26px;margin-bottom:18px;border:1px solid #dbe1e3;border-radius:16px;background:white}
.hero{background:#0f393c;color:white;border-color:#0f393c;padding:28px 30px}
.hero .bar{color:#cde5e4;font-weight:500}
.hero code{color:#e6fffa}
h1,h2,p,dl,ol{margin:0}
h1{font-size:clamp(27px,4vw,40px);line-height:1.2;letter-spacing:-.03em;margin:12px 0}
h2,summary{font-size:19px;font-weight:650;letter-spacing:-.3px}
summary{cursor:pointer}
p+p,article p{margin-top:6px}
ol{display:grid;grid-template-columns:repeat(4,1fr);padding:20px 0 0;margin-top:22px;list-style:none;border-top:1px solid #456568;gap:18px}
li{min-width:0;font-size:16px;font-weight:600}
li b{font:600 14px ui-monospace,monospace;color:#9ed9d4;margin-right:8px}
li div{margin-top:6px}
.pill{display:inline-block;font-size:13px;font-weight:600;line-height:1.4;padding:4px 10px;border-radius:7px}
.pass{background:#d1f6e7;color:#095644}
.warn,.stale{background:#ffe3cf;color:#8f3509}
.wait{background:#fff0c9;color:#734604}
.skip{background:#e7edf0;color:#435866}
small{display:block;color:#526673;font-size:13px;margin-top:4px}
h2 small{display:inline-block;background:#edf1f3;padding:1px 7px;border-radius:6px;margin-left:4px}
code,td b{font:500 14px ui-monospace,Consolas,monospace;color:#185f60}
input,select,button{min-height:39px;border:1px solid #bfccd2;border-radius:8px;padding:7px 10px;background:white;color:inherit;font:inherit;max-width:100%}
button{cursor:pointer;color:#125452;font-weight:600}
button:hover{background:#e1f4f1}
:focus-visible{outline:3px solid #136acc;outline-offset:2px}
table{border-collapse:collapse;width:100%;margin-top:18px;text-align:left;table-layout:fixed}
th,td{padding:12px 14px;vertical-align:top}
th{background:#eef3f5;font-size:13px;font-weight:600;color:#435866}
th:first-child{width:33%}
th:nth-last-child(2):not(:first-child){width:22%}
th:last-child{width:20%}
.matrix th:first-child:nth-last-child(3)+th{width:auto}
.screens th:last-child{width:45%}
td strong{display:block;font-weight:600;margin-top:2px}
tr+tr td,article+article{border-top:1px solid #e4e9ed}
article,.none,dl{margin-top:14px}
article+article{padding-top:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(238px,100%),1fr));gap:16px;margin-bottom:18px}
.cards section{margin-bottom:0}
dl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,3fr);gap:9px 16px}
dt{color:#526673}
dd{margin:0;font-weight:550}
.cards dl{grid-template-columns:auto minmax(0,1fr)}
.cards dd{text-align:right;font-variant-numeric:tabular-nums}
details dl{font-size:14px}
details dd{font:14px/1.55 ui-monospace,Consolas,monospace}
footer{color:#526673;font-size:13px}
@media(max-width:820px){
ol{grid-template-columns:repeat(2,1fr)}
section,.hero,details{padding:18px}
thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
table,tbody,tr,td{display:block;width:100%}
tr{border-top:1px solid #dbe1e3;padding:10px 0}
td{padding:5px 0}
tr+tr td{border:0}
td:before{content:attr(data-title);display:block;font-size:12px;color:#526673;margin-bottom:2px}
.filters{width:100%;gap:8px}
input{width:100%}
select{flex:1;min-width:0}
header{padding:16px 0}
}
@media(max-width:420px){li{font-size:14px}ol{gap:14px 8px}.pill{font-size:12px;padding:4px 6px}}
@media print{body{background:white}.filters{display:none}tr[hidden]{display:table-row!important}article,tr,ol{break-inside:avoid}.hero,.hero .bar,.hero code,li b{background:white;color:black}}
"""

SCRIPT = """
for (const block of document.querySelectorAll('.matrix')) {
  const controls = block.querySelector('.filters');
  const search = block.querySelector('input');
  const status = block.querySelector('select');
  const rows = block.querySelectorAll('tbody tr');
  function filter() {
    const term = search.value.trim().toLocaleLowerCase('uk');
    let count = 0;
    for (const row of rows) {
      row.hidden = (status.value && row.dataset.state !== status.value)
        || !row.textContent.toLocaleLowerCase('uk').includes(term);
      if (!row.hidden) count++;
    }
    block.querySelector('small').textContent = count + ' / ' + rows.length;
    block.querySelector('.none').hidden = count !== 0;
  }
  search.addEventListener('input', filter);
  status.addEventListener('change', filter);
  block.querySelector('button').addEventListener('click', () => {
    search.value = status.value = '';
    filter();
    search.focus();
  });
  controls.hidden = false;
}
"""


def csp_hash(text):
    return "'sha256-" + b64encode(sha256(text.encode()).digest()).decode() + "'"


def render(data):
    p, wf = obj(data.get("plan")), obj(data.get("workflow"))
    task, proof = obj(p.get("task")), obj(data.get("evidence"))
    state = str(wf.get("state", ""))
    if (proof.get("status") != "verified" or not proof.get("candidate")
            or proof["candidate"] != p.get("candidate")
            or proof["candidate"] != wf.get("candidate", p.get("candidate"))
            or (wf and (state != "READY" or wf.get("W2") != "PASS"))):
        proof = {}
    if state == "READY" and not proof:
        state = "STALE"
        wf = dict(wf, state=state, next="plan")
    title = "Версію підтверджено" if proof else STATES.get(state, "Версію не підтверджено")
    label = task.get("id") or wf.get("task") or "Приймання проєкту"
    badges = [task.get("mode") or wf.get("mode"), p.get("level"), state]
    if task.get("two_pass") or wf.get("two_pass"):
        badges.append("TWO_PASS")
    step = str(wf.get("next", ""))
    action = NEXT.get(step, "Перегляньте докази." if proof else "Звірте план і чинність доказів.")
    reason = wf.get("reason") or (not wf and obj(data.get("audit")).get("reason"))
    note = f'<p>{esc(reason)}</p>' if reason else ""
    missing = p.get("missing") or wf.get("missing") or obj(data.get("audit")).get("missing")
    if missing:
        note += "<p>Бракує · " + ", ".join(esc(g) for g in items(missing)) + "</p>"
    design_data = obj(task.get("design")) or obj(p.get("design")) or obj(wf.get("design"))
    command = f'<code>loom {esc(step)}</code>' if step in NEXT and step not in ("test then checkpoint", "implement") else ""
    if step == "test then checkpoint":
        command = "<code>loom test → loom checkpoint</code>"
    return f"""<!doctype html>
<html lang="uk"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src {csp_hash(CSS)}; script-src {csp_hash(SCRIPT)}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(label)} · Loom Lite</title><style>{CSS}</style></head><body>
<header><div class="brand"><svg aria-hidden="true" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#0f393c"/>
<path d="M8 9v15h12M14 6v12h12" fill="none" stroke="#9ee9d4" stroke-width="3"/></svg>Loom Lite</div>
Звіт про приймання</header>
<main><div class="hero"><div class="bar"><b>{esc(label)}</b>
<code>{" · ".join(esc(s) for s in badges if s)}</code></div>
<h1>{title}</h1>{note}<p>{action} {command}</p>{stages(task,wf,proof)}</div>
{sessions(wf)}{requirements(p,wf,proof)}{design(design_data)}{evidence(p,task,wf,proof)}
<footer>Локальний звіт · Після змін сформуйте новий звіт для поточної версії.</footer>
</main><script>{SCRIPT}</script></body></html>"""
