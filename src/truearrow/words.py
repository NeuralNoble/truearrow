"""What can be checked about the wording without understanding it, and the record of who has read it.

No model is involved. These rules find words that only this repo uses, titles that don't name their subject, vague words
and questions with one answer. Whether a sentence is true or easy to follow is for two fresh helpers to say: one who has
only the pictures, one who has the code. `review` writes their briefs and takes their answers.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from .fonts import width
from .index import last

# Words a developer knows from any repo. A word of the repo's own that is not in here has to be explained once.
COMMON = set("""
a an the and or of to in on at by for from with without into out up down over under after before while until as if then else when where what which who how why is are be was were been has have had do does did can could may might will would must should not no yes nor so than too very more most less least much many few any all each every both either neither one two three first second third last next previous other another same own new old early late only also again once ever never always often now still already yet here there this that these those it its they them their you your we our i me my he she
able above accept access account across act action active actual add address adjust agent ahead alert alias align allow alone along alter amount answer any api app append application apply approve approval area argument arg around array arrive ask assign assistant async attach attachment attempt attribute audio audit auth author automatic auto available average avoid await aware away
back backend background backoff backup bad balance bar base basic batch become begin behavior behaviour below best better between big binary bind bit blank block board body book bool boot border bot bottom box branch break brief bring broadcast browser budget buffer bug build builder builtin bulk bundle burst busy button byte
cache calculate calendar call callback cancel candidate canonical cap capture card carry case catch category cause center central certain chain change char character chat check checkpoint child choice choose chunk claim class clean clear cli click client clip clock clone close cloud cluster code collect collection column combine command comment commit common compact company compare complete completion component compose compress compute computer condition config configuration confirm conflict connect connection connector consider console constant consume consumer contact contain container content context continue control convert cookie copy core correct cost count counter cover crash create credential cron current cursor custom customer cut cycle
daemon data database date datetime day db dead deadline deal debounce debug decide decision declare decode default defer define delay delegate delete deliver delivery demand deny depend dependency deploy depth derive describe description design desktop detail detect developer device diff different digest direct directory disable disabled discard discover disk dispatch dispatcher display do doc document domain done double download draft drain draw driver drop dry due dump duplicate duration during dynamic
earlier earliest easy echo edge edit editor effect effort element email embed emit empty enable encode end endpoint engine enough enqueue ensure enter entire entry enum env environment equal error escape etc evaluate even event exact example except exception exchange exclude execute execution executor exist exit expand expect expire explicit export expose express extend extension extern external extra extract
factory fail failure fallback false family far fast fatal feature feed fetch field file fill filter final find finish fire fit five fix flag flat flow flush folder follow font foot force form format forward found four frame free fresh friend front frozen full function further future
gap garbage gather general generate generator get git give global go good graph grant great group grow guard guess guide
half hand handle handler hang happen hard hash head header health hear heavy held hello help helper here hidden hide high history hit hold home hook host hot hour html http human
icon id idea identifier identity idle ignore image immediate implement import improve include incoming increase increment index info inform information inherit init initial inject inline inner input insert inside inspect install instance instead instruction int integer interface internal interrupt interval invalid invoke isolate issue item iterate iteration itself
job join journal json judge jump just
keep key kill kind know knowledge known
label lack lambda language large late later latest launch layer layout lazy lead leaf lean learn leave left length let letter level library life lifecycle light like limit line link list listen listener literal little live load loader local locate location lock log logger login long look lookup loop lose loss lost lot low
machine mail main maintain make manage manager manifest manual map mark marker mask match material max maximum mean measure media meet member memory mention menu merge message meta metadata method middle mime min minimum minute mirror miss missing mix mobile mock mode model modify module moment monitor month mount move multiple mutate mutation mute mutex
name namespace native near necessary need nest network node none normal normalize note nothing notice notification notify null number numeric
object alive observe observer occur offer offline offset ok omit online open operation operator option optional order ordinary organization origin original outcome outgoing output outside overflow override overview overwrite owner own
pack package page pair panel parallel parameter param parent parse parser part partial participant particular party pass password past patch path pattern pause pay payload payment peer pending people per perform period permanent permission permit persist person personal phase phone photo pick picture piece pin ping pipe pipeline place placeholder plain plan platform play plug plugin point policy poll pool pop port position possible post prefer preference prefix prepare present preserve press prevent preview price primary print prior priority private problem proceed process processor produce product profile program progress project promise prompt proof proper property protect protocol prove provide provider proxy public publish pull pure purge purpose push put python
quality query question queue quick quiet quit quota quote
race random range rate raw reach react read reader ready real reason receive recent recipient recognize recommend reconnect record recover recovery recursive redirect reduce ref refer reference refresh refuse region register registry regular reject relate relation relative release relevant reload remain remember remind reminder remote remove rename render renew repair repeat replace reply repo report repository represent request require reserve reset resize resolve resolver resource respond response rest restart restore restrict result resume retain retrieve retry return reuse reverse review revoke rewrite right role roll room root rotate round route router routine row rule run runner runtime
safe sample sanitize save scan schedule scheduler schema scope score screen script scroll search second secret section secure security see seed seem segment select selection self send sender sent say said such ids cleanup business own whose while though sense sentence separate sequence serial serialize series serve server service set setting settle setup several shape share shared sheet shell shift ship short show shut shutdown side sign signal signature silent similar simple simulate simulated simulation since single site size skip slash sleep slice slot slow small smart snapshot socket soft software solve some sort sound source space spare spawn speak special specific speed spend split stable stack stage stale stand standard start startup stat state statement static station status stay stdin stdout step stick stop storage store stream strict string strip strong structure style sub subject submit subprocess subscribe subscription success suffix suggest suit sum summary summarize supply support sure suspend swap switch symbol sync synchronize synthetic system
table tag tail take talk target task team tell temp template temporary term terminal terminate test text theme thing think thread threshold throttle throw ticket time timeout timer timestamp tiny title today together token tool top topic total touch trace track traffic transaction transcript transfer transform translate transport trash travel tree trigger trim trouble true truncate trust try turn tuple type typing
ui uncaught undefined undo unicode unique unit unknown unless unlock unread unsafe unsubscribe unused update upgrade upload upper upstream uri url usage use user usual util utility
valid validate validation value variable variant vary vendor verb verify version via video view virtual visible visit voice void volume
wait walk want warn warning watch watcher way web webhook website week weight well whole wide widget width wildcard win window wire wish word work worker workflow world worse wrap wrapper write writer wrong
abort archive attribute backlog behave blob broken bucket built catalog chosen clamp cleaned coalesce compact concurrency concurrent configure consent count criteria definition derive detach diagnostic does doing done down drawn driven eligible elapsed enclosing estimate evict exceed excess explain explanation fell fetch finite formed forth gave given gone got grew hint held idempotent identical inactive inbound inclusive indeed infer inferred intent invocation keep kept known later least led left lent lifetime made malformed manage mapping matching mentioned merely met ms nested none notable obtain occupied off old oldest optimistic outbound overlap own overlay partial passed permitted plus precede precision prior promote proven provision purely ran reached rebuild redact relay resolution respective retained revision ring rough safely semantic several shown solely somewhat spent stood strategy subagent subset substitute subtle succeed suitable taken teardown thin thought threw thrown thus tolerate took topmost toward truncation ultimate unable unchanged unfinished unify unlike unrelated unsent refusal safety unwrap usable verbatim whatever whether whichever wholly within written wrote
year yield zero zone zoom bookmark cart shop buy sell book friend about fact food drink grocery ride car trip house city street music game movie school doctor weather news
blue green red white dark colour color family child animal water air fish tooth hair
""".split()) - {"turn", "world"}  # everyday words that repos like to give a meaning of their own

KNOWN = set("SIGTERM SIGINT SIGKILL SIGHUP KB MB GB TB AI API APIS ASCII AWS CI CLI CPU CRUD CSS CSV DB DELETE DM DNS EOF FAQ FIFO GCP GET GIF GPU HEAD HTML HTTP HTTPS ID IDS IDE IO IP JPEG JPG JS JSON JSONL JWT LLM LLMS LRU MD MIME NPM OK OS PATCH PC PDF PID PNG POST PR PUT QR RAM REST SDK SMS SQL SSE SSH SSL SVG TCP TLS TS TTL UDP UI URI URL URLS US USB UTC UTF UUID VM WS XML YAML ZIP README TODO TRUE FALSE NULL AND OR NOT I A GPT".split())
BRANDS = set("""android apple aws azure chrome chromium claude discord docker electron facebook firefox gemini github gitlab gmail google ios instagram java
javascript jira kafka kubernetes linear linux mac macos matrix microsoft mongo mongodb mysql node notion openai anthropic outlook postgres postgresql python react
redis safari shopify signal slack sqlite stripe teams telegram twilio twitter typescript ubuntu webkit whatsapp windows youtube""".split())
AGAIN = re.compile(r"^\w+ (?!it\b|them\b|they\b)(the |an? )?[\w ]+?,? (and|then) \w+ (it|them)( \w+)?$", re.I)  # "Fill the template and print it" says what "it" is
PRONOUN = re.compile(r"^(?:\S+\s+){0,2}(it|them|they)\b|^(?:\S+\s+){1,4}(it|them|they)\W*$", re.I)  # early in a title, or closing a short one
LOOSE = {r"things?": "name what they are", r"stuff": "name what it is", r"something": "name what it is", r"somehow": "say how", r"and so on": "name the rest or leave it out",
         r"goes? wrong": "name the failure", r"magic(al(ly)?)?": "say how it works", r"pretend(s|ed)?": "the exact word is 'simulated', 'mock' or 'fake'",
         r"tid(y|ies) up": "name the operation: format, trim, delete", r"boils? down": "the exact word is 'summarize'", r"brain": "name the component"}
LONG = 22                  # words in one sentence
TERM, ABOUT = 90, 110      # characters in an explanation, and in the sentence on what the program is
ROOM = 164                 # width of a line in the narrowest block
MANY = 5                   # own words on one picture


PIECE = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def bare(w):
    """The plain form of a word, good enough to look it up: sessions -> session, retries -> retry."""
    w = w.lower()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(ss|x|ch|sh|z)es$", w):
        return w[:-2]
    return w[:-1] if len(w) > 3 and w.endswith("s") and not re.search(r"(ss|us|is)$", w) else w


def common(w):
    """Does a developer know this word from any repo? Tries it without un-, re- and so on, and without -ed, -ing, -er and so on."""
    w = bare(w)
    forms = {w, re.sub(r"^(un|re|pre|mis|non|sub)(?=[a-z]{4})", "", w)}
    for x in list(forms):
        for end in ("ed", "ing", "er", "est", "ly", "d", "r", "or", "ion", "able", "ment"):
            if x.endswith(end) and len(x) - len(end) >= 3:
                s = x[: -len(end)]
                forms |= {s, s + "e", s[:-1] if s[-1:] == s[-2:-1] else s, s[:-1] + "y" if s.endswith("i") else s}
    return bool(forms & COMMON)


def parts(name):
    return {bare(x) for x in PIECE.findall(name)}


def named_after(index):
    """Words that the repo built names from: word -> (how many names, the best place to read what it means)."""
    n, best, edge = Counter(), {}, Counter()
    for i, s in index.sym.items():
        if s["kind"] == "file":
            continue
        name = last(s["qual"])
        ws, line = parts(name), [bare(x) for x in PIECE.findall(name)]
        if s["kind"] != "func" and line:  # AbortedRun is about a run. What stands in the middle of a long name says little
            edge.update({line[0], line[-1]})
        for w in ws:
            n[w] += 1
            rank = (s["kind"] == "func", len(ws), -(s["b"] - s["a"]))  # a class called after it says most, then the shortest name
            if w not in best or rank < best[w][0]:
                best[w] = (rank, i)
    return {w: (n[w], best[w][1], edge[w]) for w in n}


def wordings(spec, notes=False):
    """Every piece of text on the pictures: (where, what it is, text, its board)."""
    for b in spec["boards"]:
        yield b["id"], "picture title", b["title"], b
        yield b["id"], "line under the title", b.get("says", ""), b
        for k in b["blocks"]:
            yield f"{b['id']}.{k['id']}", "title", k["title"], b
            yield f"{b['id']}.{k['id']}", "text", k.get("text", ""), b
            if notes:
                for f in k.get("forks", []):
                    yield f"{b['id']}.{k['id']}", "note", f["says"], b
        for a in b.get("arrows", []):
            ref = f"{b['id']}: {a['from']} -> {a['to']}"
            yield ref, "arrow label", a.get("when") or a.get("label") or "", b
            yield ref, "end", a.get("ends", ""), b


def tokens(text):
    """Plain words of a text. What is written as code (snake_case, camelCase, names with a dot or a slash) is a name, not a word."""
    out = []
    for w in re.findall(r"[^\s,;:!?\"“”()\[\]{}]+", text):
        w = w.strip(".'’`*").removesuffix("'s").removesuffix("’s")
        if re.search(r"[_/.@$<>=\d#]|[a-z][A-Z]", w):
            continue
        out += [x for x in re.split(r"[-–—']", w) if x]
    return out


def explained(spec):
    """Words that are settled. A term of several words covers each of them."""
    return {bare(w) for k in spec.get("terms") or {} for w in [k, *tokens(k)]}


def terms_on(spec, board):
    """The explanations a picture needs: words of this repo that stand on it, in the order they come."""
    text = " ".join(t for _, _, t, _ in wordings({"boards": [board]}))
    names = [x for w in re.findall(r"[A-Za-z]*[a-z][A-Z][A-Za-z]*", text) for x in parts(w)]  # FailedJobRegistry speaks of a registry too
    out, known = [], spec.get("terms") or {}
    for k, v in sorted(known.items(), key=lambda x: -len(tokens(x[0]))):
        seen = {bare(w): n for n, w in reversed(list(enumerate(tokens(text) + names)))}
        words = [bare(w) for w in tokens(k)]
        if v and not words and (m := re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text, re.I)):  # a name such as h11
            out.append((len(tokens(text[:m.start()])), k, v))
        if v and words and all(w in seen for w in words) and (len(words) == 1 or re.search(rf"\b{re.escape(k)}", text, re.I)):
            out.append((len(tokens(text[:text.lower().find(k.lower())])) if len(words) > 1 else seen[words[0]], k, v))
            if len(words) > 1:  # "query cache" is explained as a whole, so it doesn't call for "query"
                text = re.sub(rf"\b{re.escape(k)}", lambda m: "_ " * len(words), text, flags=re.I)
    return [(k, v) for _, k, v in sorted(out)]


def key(where, text):
    return where + " " + hashlib.sha1(text.encode()).hexdigest()[:8]


def findings(index, spec):
    """What stands out in the wording, each with a way to fix it: (where, what to do, key)."""
    out, known, own = [], explained(spec), named_after(index)
    repo = {bare(x) for x in re.findall(r"[A-Za-z]+", index.name)}
    kept = {x["key"] for x in spec.get("kept", [])}

    def say(where, text, what):
        k = key(where, text + what[:12])
        if k not in kept:
            out.append((where, what, k))
    seen = {}
    for where, what, text, b in wordings(spec, True):
        for w in tokens(text) if what != "note" else ():
            s = bare(w)
            if len(w) > 1 and w.isupper():
                if w not in KNOWN and w.rstrip("S") not in KNOWN and s not in known and s not in repo:
                    seen.setdefault((s, w), []).append(where)
            elif s in own and s not in known and s not in repo and s not in BRANDS and not common(w) and (own[s][2] or own[s][0] >= 5 + len(index.sym) // 4000):
                seen.setdefault((s, w.lower()), []).append(where)
        if what in ("title", "picture title"):
            m = not AGAIN.match(text) and PRONOUN.search(text)
            if m:
                say(where, text, f"{what} \"{text}\": '{m[1] or m[2]}' has nothing to point back to in a title. Name it")
        if what in ("arrow label", "end", "note") and re.match(r"(it|they|this|that)\b", text, re.I):
            say(where, text, f"{what} \"{text}\": say what '{text.split()[0]}' is")
        for pat, fix in LOOSE.items():
            m = re.search(rf"\b{pat}\b", text, re.I)
            if m:
                say(where, text, f"{what} \"{text}\": '{m[0]}' is vague or loose, {fix}")
        for w in text.split() if what in ("title", "text") else ():
            if width(w, 14 if what == "title" else 12, 600 if what == "title" else 400) > ROOM:
                say(where, text, f"{what}: '{w}' is too long for one line and would be broken in the middle. Shorten it")
        for s in re.split(r"(?<=[.!?])\s+", text):
            if len(s.split()) > LONG:
                say(where, text, f"{what}: a sentence of {len(s.split())} words, split it: \"{s[:60]}...\"")
    merged = {}
    for (s, w), places in seen.items():
        merged.setdefault(s, [w, []])[1].extend(places)
    for s, (w, places) in sorted(merged.items(), key=lambda x: -len(x[1][1])):
        at = own.get(s)
        more = f" and {len(places) - 1} more places" if len(places) > 1 else ""
        out.append((places[0], f"'{w}' is a word of this repo ({f'see {at[1]}' if at else 'a short form'}; on {places[0]}{more}). Explain it once with 'terms': "
                               f"{{\"{w}\": \"...\"}}. If developers use it everywhere with this meaning, give it an empty text", "term " + s))
    ways, titles, first = {}, {}, (spec.get("plan") or [{}])[0].get("id")
    for b in spec["boards"]:
        for a in b.get("arrows", []):
            f = a["from"] if "." in a["from"] else f"{b['id']}.{a['from']}"
            ways.setdefault(f, []).append(a)
    for b in spec["boards"]:
        used = [k for k, _ in terms_on(spec, b)]
        if len(used) > MANY:
            say(b["id"], " ".join(used), f"{len(used)} words of the repo's own on one picture ({', '.join(used)}), more than {MANY}: use a plain phrase for the ones a reader won't meet again")
        for k in b["blocks"]:
            ref = f"{b['id']}.{k['id']}"
            if k.get("kind") == "decision" and len(ways.get(ref, [])) < 2:
                say(ref, k["title"], f"\"{k['title']}\" is a decision with {len(ways.get(ref, []))} way out. Draw each answer as an arrow. If both answers lead to the same block, "
                                     "make it a 'step' whose title says what is done and whose text says when")
            if k["title"].endswith("?") and k.get("kind", "step") != "decision":
                say(ref, k["title"], f"title \"{k['title']}\" asks a question, but the block is not a decision. Say what the step does")
            if b["id"] != first:  # the first picture sums up the others, so it may say the same
                titles.setdefault(k["title"].lower(), []).append((ref, tuple(k.get("code") or []), k.get("lines")))
    for t, rows in titles.items():
        if len({(c, str(l)) for _, c, l in rows if c}) > 1:
            say(rows[0][0], t, f"{', '.join(r for r, _, _ in rows)} have the same title \"{t}\" for different code: say what sets them apart")
    return out


# -- two fresh helpers -----------------------------------------------------

def ways(board, block):
    """What the arrows out of a block say: (the condition or the data, where the arrow goes or how the path ends)."""
    title = {k["id"]: k["title"] for k in board["blocks"]}
    return [(a.get("when") or a.get("label") or "", a.get("ends") or title.get(a["to"], a["to"])) for a in board.get("arrows", [])
            if a["from"] == block["id"] and (a.get("when") or a.get("label") or a.get("ends"))]


def stamp(board, block, notes=False):
    """Changes when the words of a block change, or those on the arrows out of it. The checker reads the notes too."""
    said = [block["title"], block.get("text", "")] + [a.get(k, "") for a in board.get("arrows", []) if a["from"] == block["id"] for k in ("when", "label", "ends")]
    said += [f["says"] for f in block.get("forks", [])] if notes else []
    return hashlib.sha1(re.sub("[`']", "", "\n".join(said)).encode()).hexdigest()[:10]  # quotes don't change what a text says


def blocks(spec):
    return {f"{b['id']}.{k['id']}": (b, k) for b in spec["boards"] for k in b["blocks"]}


def notes(spec):
    """The sentences around the blocks, which only the checker reads: what the program is, what each picture shows, the explained words."""
    used = dict(x for b in spec["boards"] for x in terms_on(spec, b))
    return ({"about": spec["about"]} if spec.get("about") else {}) | {f"{b['id']}:says": b["says"] for b in spec["boards"] if b.get("says")} | {f"word:{k}": v for k, v in used.items()}


def to_read(spec, by):
    """What a helper has to read, each with a stamp that changes with the words."""
    out = {ref: stamp(b, k, by == "checker") for ref, (b, k) in blocks(spec).items()}
    if by == "checker":
        out |= {ref: hashlib.sha1(v.encode()).hexdigest()[:10] for ref, v in notes(spec).items()}
    return out


def bad(row):
    return row.get("verdict") in ("loose", "false") or isinstance(row.get("clear"), int) and row["clear"] <= 3


def reviewed(spec):
    """For each kind of helper: blocks or sentences nobody read, those whose fault still stands, those reworded since they were read."""
    got, out, kept = spec.get("review") or {}, {}, {x["key"] for x in spec.get("kept", [])}
    for by in ("reader", "checker"):
        rows, unread, open_, since = got.get(by, {}), [], [], []
        for ref, now in to_read(spec, by).items():
            r = rows.get(ref)
            if not r:
                unread.append(ref)
            elif r["stamp"] != now:
                since.append(ref)
            elif bad(r) and f"{by} {ref} {r['stamp']}" not in kept:
                open_.append((ref, r))
        out[by] = (unread, open_, since)
    return out


READER = """# Brief for a fresh reader

You are a developer. You know programming, but you have never seen this repo. Open the pictures listed below and nothing else: no code, no
search, no other files of this folder. Read each picture once, from top to bottom, the way you would on your first day. Be blunt.

For every block in the list write what you think it does, in your own words. Then judge the wording, not the arrows:

- `clear`: 5 = clear on first read, 4 = clear after a second look, 3 = I had to guess, 2 = I guessed and I'm not sure, 1 = no idea
- `fault`: "" or one of: vague, inexact, figurative, talks down, hard English, unexplained word
- `better`: leave it out, or {{"title": "...", "text": "..."}} with a better wording for one or both. Titles have at most 34 characters, texts at most 110

{pictures}

Write your answer to `{answer}` as JSON, one entry for every block:

    {{"by": "reader", "blocks": {{"{example}": {{"does": "...", "clear": 4, "fault": "vague", "better": {{"title": "..."}}}}}}}}
"""

CHECKER = """# Brief for a fresh checker

You are a developer who checks whether the words on some pictures are exact. The code is in `{repo}`. Read only: change nothing, and never run or install it.
You did not write these words, so take none of them on trust: open the code named with each block and read it, with what it calls.
Look only at that code and at this file. Everything else in the folder of this file was written by others who worked on the pictures.

- `verdict`: "true", "loose" (a simplification that would give a developer a wrong idea) or "false"
- `why`: for loose and false, what the code does, with file:line
- `better`: for loose and false, an exact wording of what is wrong: {{"title": "...", "text": "...", "note": "...", "arrow": "..."}}, only those that must change.
  At most 34 characters for a title, 110 for a text, 90 for a note under the picture, 30 for the words on an arrow

The words on an arrow are the condition or the data. Check them with the block that the arrow leaves; a wrong one makes that block loose or false.
The same goes for the notes under the picture: open each cited line. A wrong or unclear note makes its block loose or false; quote it in `why`.
Look out for: what is returned and what is raised, the order of steps, what really decides a branch, "always" and "only", who does it.
Simple words are fine, and so is leaving detail out, as long as what is said is right. A box has room for one or two facts. "usually" or
"by default" is enough for a rare exception: don't call a sentence loose because it leaves one out in this way. A better wording says less,
not more: change or drop the wrong part, and don't add an exception to every sentence.

{notes}{blocks}

Write your answer to `{answer}` as JSON, one entry for every name in `backquotes` above:

    {{"by": "checker", "blocks": {{"{example}": {{"verdict": "loose", "why": "...", "better": {{"text": "..."}}}}}}}}
"""


def briefs(index, spec, folder, pictures):
    """Write both briefs, for the blocks that were never read or were reworded since. Returns how many blocks each covers."""
    folder.mkdir(parents=True, exist_ok=True)
    todo, n = reviewed(spec), {}
    for by in ("reader", "checker"):
        unread, open_, since = todo[by]
        want = set(unread) | set(since)
        path = folder / f"{by}.md"
        n[by] = len(want)
        if not want:
            path.unlink(missing_ok=True)
            continue
        rows = []
        for b in spec["boards"]:
            mine = [(f"{b['id']}.{k['id']}", k) for k in b["blocks"] if f"{b['id']}.{k['id']}" in want]
            if mine and by == "reader":
                rows.append(f"`{pictures[b['id']]}`\n" + "\n".join(f"- `{r}`: {k['title']}" for r, k in mine))
            elif mine:
                rows.append(f"## {b['title']}\n" + "\n".join(
                    f"- `{r}`: **{k['title']}** {k.get('text', '')}\n  code: {', '.join(k.get('code') or ['outside the repo'])}" + (f", lines {k['lines'][0]}-{k['lines'][1]}" if k.get("lines") else "")
                    + "".join(f"\n  arrow: \"{w}\" to {t}" if w else f"\n  the path ends: {t}" for w, t in ways(b, k))
                    + "".join(f"\n  note under the picture: \"{f['says']}\" ({', '.join(f['at'])})" for f in k.get("forks", [])) for r, k in mine))
        example = sorted(want & set(blocks(spec)) or want)[0]
        fill = {"pictures": "\n\n".join(rows), "blocks": "\n\n".join(rows), "answer": folder / f"{by}.json", "example": example, "repo": index.repo,
                "notes": "".join(f"- `{ref}`: {v}\n" for ref, v in notes(spec).items() if ref in want)}
        if fill["notes"]:
            fill["notes"] = ("## Sentences around the blocks\nWhat the program is, what each picture shows, and the explained words. Check these too; `better` is then "
                             '{"text": "..."}, up to 110 characters (90 for a word).\n' + fill["notes"] + "\n")
        path.write_text((READER if by == "reader" else CHECKER).format(**fill))
    return n


def take(spec, answer):
    """Check one helper's answer and add it to the spec. Returns an error, or None."""
    by, rows = answer.get("by"), answer.get("blocks")
    if by not in ("reader", "checker") or not isinstance(rows, dict):
        return 'an answer looks like {"by": "reader" or "checker", "blocks": {"board.block": {...}}}'
    all_ = to_read(spec, by)
    for ref, r in rows.items():
        if ref not in all_:
            return f"no block {ref}"
        if by == "reader" and (r.get("clear") not in (1, 2, 3, 4, 5) or not r.get("does")):
            return f"{ref}: a reader gives 'does' and 'clear' from 1 to 5"
        if by == "checker" and (r.get("verdict") not in ("true", "loose", "false") or r["verdict"] != "true" and not r.get("why")):
            return f"{ref}: a checker gives 'verdict' (true, loose or false), and 'why' unless it is true"
    done = spec.setdefault("review", {}).setdefault(by, {})
    for ref, r in rows.items():
        done[ref] = {k: r[k] for k in ("does", "clear", "fault", "verdict", "why", "better") if r.get(k)} | {"stamp": all_[ref]}
    return None


def fault(by, r):
    if isinstance(r.get("better"), dict):
        r = {**r, "better": "; ".join(f"{k}: {v}" for k, v in r["better"].items() if v)}
    if by == "reader":
        return f"reader: clear {r['clear']} of 5{', ' + r['fault'] if r.get('fault') else ''}. The reader took it as: {r['does']}" + (f" Suggested: {r['better']}" if r.get("better") else "")
    return f"checker: {r['verdict']}. {r['why']}" + (f" Suggested: {r['better']}" if r.get("better") else "")

