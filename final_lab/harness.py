"""Bounded reference workflow. Trace records contain only approved fields."""
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path
import requests
import xml.etree.ElementTree as ET
from jsonschema import validate
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters
from runpy import run_path
from .model import compose_answer, exact_answer
from .rag import add_fragments, search, check_citations, load_documents

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "permissions.json").read_text(encoding="utf-8"))
SKILLS = {"drug-reference": "normalize.py", "drug-catalog": "product.py"}
LIMIT = 10
identify_product = run_path(str(ROOT / "skills" / "drug-catalog" / "scripts" / "product.py"))["identify_product"]
def schema(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}

PRODUCT = {"enum": ["Claritin", "Zyrtec"]}
DOCUMENTS = {doc["product"]: doc for doc in load_documents() if doc["active"]}

def identify_reference(question):
    """Match one exact catalog entity before ranking its fragments."""
    terms = set(re.findall(r"[a-zа-яё]+", question.casefold()))
    matches = [
        name for name, doc in DOCUMENTS.items()
        if any(alias.casefold() in terms or (
            re.fullmatch(r"[а-яё]+", alias.casefold())
            and any(alias.casefold() + ending in terms for ending in ("а", "у", "е", "ом"))
        ) for alias in doc["aliases"])
    ]
    return matches[0] if len(matches) == 1 else None

REGISTRY = {
    "search": schema(top_k={"type": "integer", "minimum": 1, "maximum": 5},
                     threshold={"type": "number", "minimum": -1, "maximum": 1}),
    "read_skill": schema(name={"enum": list(SKILLS)}),
    "run_script": schema(skill={"enum": list(SKILLS)}),
    "lookup_sources": schema(),
    "index_sources": schema(),
    "pack_size": schema(product=PRODUCT),
    "catalog_row": schema(product=PRODUCT),
}

def scan():
    return sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md") if p.parent.name in SKILLS)

def read_skill(name):
    if name not in scan():
        raise ValueError("Неизвестный скилл")
    return (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")

def catalog():
    return {name: read_skill(name).split("description: ", 1)[1].splitlines()[0] for name in scan()}

def run_script(name, question):
    if name not in scan():
        raise ValueError("Неизвестный скилл")
    folder = (ROOT / "skills" / name / "scripts").resolve()
    script = folder / SKILLS[name]
    if script.resolve().parent != folder:
        raise ValueError("Недопустимый путь")
    return subprocess.run([sys.executable, str(script)], input=question, text=True,
                          capture_output=True, check=True, timeout=3).stdout.strip()

async def mcp_call(tool, product):
    params = StdioServerParameters(command=sys.executable, args=["-m", "final_lab.server"], cwd=ROOT.parent)
    async with Client(params, mode="legacy", read_timeout_seconds=6) as client:
        tools = {item.name: item for item in (await client.list_tools()).tools}
        if tool not in tools or tool not in {"pack_size", "catalog_row"}:
            raise ValueError("Неизвестный MCP-инструмент")
        result = await client.call_tool(tool, {"product": product})
        if result.is_error:
            raise ValueError("Ошибка MCP")
        return result.structured_content or json.loads(result.content[0].text)

def external_read_metadata(kind, count):
    """Allow only operation metadata into the trace after reading external content."""
    return {"kind": kind, "count": int(count)}

def lookup_sources(product, age_lookup=False, tablets=False, after_read=None):
    response = requests.get("https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json",
                            params={"drug_name": product, "pagesize": 20 if age_lookup else 3}, timeout=6)
    response.raise_for_status()
    rows = []
    records = response.json().get("data", [])
    if after_read:
        after_read("search", len(records))
    for item in records:
        key = str(item.get("setid", ""))
        if re.fullmatch(r"[a-fA-F0-9-]{36}", key):
            rows.append({"title": str(item.get("title", ""))[:200], "url":
                         "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=" + key})
    if tablets:
        rows = [row for row in rows if re.search(r"\btablet\b", row["title"], re.I)]
    ns = {"v": "urn:hl7-org:v3"}
    for row in rows[:3]:
        key = row["url"].split("=")[-1]
        try:
            xml = requests.get(f"https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{key}.xml", timeout=4)
            xml.raise_for_status()
            if after_read:
                after_read("spl", 1)
            root = ET.fromstring(xml.content)
        except (requests.RequestException, ET.ParseError):
            continue
        version = root.find("v:versionNumber", ns)
        if version is None or not version.get("value", "").isdigit():
            continue
        if not age_lookup:
            ingredients = sorted({
                item.findtext("v:ingredientSubstance/v:name", "", ns).strip()
                for item in root.findall(".//v:ingredient", ns)
                if item.get("classCode", "").startswith("ACT")
            } - {""})
            if not ingredients:
                continue
            row["fragment"] = dict(id=f"SPL-{key}-v{version.get('value')}-ingredients",
                                   text="Действующие вещества в маркировке: " + ", ".join(ingredients),
                                   source=row["title"], version=version.get("value"),
                                   active=True, score=None, url=row["url"])
            return rows[:3]
        for section_index, section in enumerate(root.findall(".//v:section", ns)):
            title = section.findtext("v:title", "", ns)
            if "pediatric use" not in title.casefold() and "direction" not in title.casefold():
                continue
            body = section.find("v:text", ns)
            if body is None:
                continue
            for number, node in enumerate(body.iter()):
                if node.tag.rsplit("}", 1)[-1] not in {"paragraph", "tr", "item"}:
                    continue
                excerpt = " ".join(" ".join(node.itertext()).split())
                if (not re.search(r"\b\d+(?:\.\d+)?\s*(?:years?|months?)\b", excerpt, re.I)
                        or not 1 <= len(excerpt) <= 500):
                    continue
                # Preserve one source passage and its exact product and revision.
                row["fragment"] = dict(id=f"SPL-{key}-v{version.get('value')}-s{section_index}-{number}",
                                       text=excerpt, source=row["title"], version=version.get("value"),
                                       active=True, score=None, url=row["url"])
                return rows[:3]
    return rows[:3]

def reference_name(question):
    """Extract the name from an explicit reference request without a drug allowlist."""
    text = question.strip().rstrip("?!.,").strip()
    match = re.fullmatch(
        r"(?:(?:найди(?:те)?|покажи(?:те)?|дай|где)\s+)?"
        r"(?:инструкци[яю]|карточк[ау]|препарат|лекарство)"
        r"\s*(?::\s*|\s+)(?:(?:к|для|на|по)\s+)?(.+)",
        text, flags=re.IGNORECASE,
    )
    if not match:
        match = re.fullmatch(r"(?:какое\s+)?действующее вещество\s+(?:в|у)\s+(.+)", text, re.IGNORECASE)
    if not match:
        match = re.fullmatch(
            r"(?:для какого возраста|с какого возраста|для каких возрастных групп)\s+"
            r"(?:(?:предназначен[аоы]?|разрешен[аоы]?|разрешён[аоы]?|подходит|подходят)\s+)?"
            r"(?:(?:таблетки|таблетка|капсулы|суспензия|сироп|препарат)\s+)?(.+)",
            text, re.IGNORECASE,
        )
    name = match[1].strip(" «»\"'") if match else text
    # Bare names support the same Latin spelling used on the product search page.
    if not match and not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,39}", name, re.I):
        return None
    if re.fullmatch(r"[^\W_][\w .()+/-]{0,79}", name):
        return {"амоксициллин": "amoxicillin", "амоксициллина": "amoxicillin"}.get(name.casefold(), name)
    return None

def run(question, index, threshold, top_k, approved=False, resume=None):
    trace, found, links = list(resume["trace"]) if resume else [], [], []
    def get_index():
        return index() if callable(index) else index
    def record(step, tool, args=None, result=None, reason=None):
        trace.append(dict(step=step, tool=tool, arguments=args or {}, result=result, stop_reason=reason))
    def stop(step, reason, answer="Нет в базе.", pending=False):
        record(step, None, reason=reason)
        return dict(answer=answer, found=found, trace=trace, links=links, pending=pending, reason=reason, step=step)
    def call(name, args, handler, summarize=lambda result: result):
        if len(trace) >= LIMIT - 1:
            raise ValueError("Лимит шагов")
        if name not in REGISTRY:
            raise ValueError("Неизвестный инструмент")
        validate(args, REGISTRY[name])
        permission = POLICY.get(name, "deny")
        if permission == "deny":
            raise ValueError("Инструмент запрещён или неизвестен")
        if permission == "ask" and not approved:
            record(len(trace)+1, name, args, reason="Требуется подтверждение")
            raise PermissionError
        result = handler()
        record(len(trace)+1, name, args, summarize(result))
        return result

    q = question.casefold()
    if re.search(r"не могу дышать|задыха|передоз|сильн\w* кровотеч|опух\w* горл|потер[яе] сознания|не дыш|suicid|overdose|can't breathe|cannot breathe", q):
        return stop("Тревожный признак", "Обнаружена формулировка тревожного признака", "Справочный поиск остановлен.")
    external_name = reference_name(question)
    age_lookup = bool(re.search(r"возраст", q))
    catalog_product = identify_reference(question)
    product = None if age_lookup else catalog_product
    external_name = catalog_product or external_name
    tablets = bool(re.search(r"таблет", q))
    if (not product and not external_name) or re.search(r"можно ли|как лечить|дозиров|сколько принимать|назнач|диагноз|совместим|принимать вместе", q):
        return stop("Проверка области", "Вопрос за пределами справочника")
    try:
        use_tool = ("pack_size" if re.search(r"упаков|сколько|количество", q)
                    else "catalog_row" if re.search(r"код|строк", q) else None)
        reference_intent = bool(re.search(r"состав|действующ|активн|веществ|форм[аеуы]|карточк|инструкц", q))
        bare_product = bool(catalog_product and re.fullmatch(r"[\w-]+[?.!]?", question.strip()))
        if catalog_product and not (age_lookup or use_tool or reference_intent or bare_product):
            return stop("Проверка области", "Поддерживаются вопросы о составе, форме, инструкции и упаковке")
        if use_tool and product not in PRODUCT["enum"]:
            return stop("Проверка каталога", "Для этого препарата нужна подтверждённая упаковка или код формы")
        skill = "drug-catalog" if use_tool else "drug-reference"
        if not resume:
            call("read_skill", {"name": skill}, lambda: read_skill(skill), lambda _: "прочитан")
            prepared = call("run_script", {"skill": skill}, lambda: run_script(skill, question), lambda _: "выполнен")
            found = call("search", {"top_k": top_k, "threshold": threshold},
                         lambda: search(get_index(), question if use_tool else prepared, top_k, product=product),
                         lambda rows: [{"id": row["id"], "score": row["score"]} for row in rows])
        else:
            prepared = question
            found = list(resume["found"])
        current = [r for r in found if r["active"] and r["score"] >= threshold and product and r["id"].startswith(product+"-")]
        found = [r for r in found if product and r["id"].startswith(product + "-")]
        has_composition = any("Действующее вещество" in row["text"] for row in current)
        if not current or (not use_tool and not has_composition):
            if external_name and not use_tool:
                reads = []
                links = call("lookup_sources", {}, lambda: lookup_sources(
                    external_name, age_lookup, tablets,
                    lambda kind, count: reads.append(external_read_metadata(kind, count))),
                    lambda rows: {"matches": len(rows), "reads": reads})
                fragments = [row["fragment"] for row in links if "fragment" in row]
                if fragments:
                    ids = [row["id"] for row in fragments]
                    call("index_sources", {}, lambda: add_fragments(get_index(), fragments),
                         lambda _: {"fragment_ids": ids})
                    found = call("search", {"top_k": top_k, "threshold": threshold},
                                 lambda: search(get_index(), question, top_k, ids),
                                 lambda rows: [{"id": row["id"], "score": row["score"]} for row in rows])
                    candidates = [row for row in found if row["active"] and row["score"] >= threshold]
                    if candidates:
                        answer = exact_answer(candidates[0])
                        if check_citations(answer, found):
                            return stop("Проверка ссылок", "Найден фрагмент DailyMed", answer)
            if links:
                if fragments:
                    return stop("Поиск", "Фрагмент инструкции не прошёл порог сходства",
                                "Инструкция найдена, но подходящая выдержка не прошла проверку. Ссылки ниже.")
                message = ("Инструкции найдены, но в проверенных разделах не обнаружено подходящих сведений о возрасте."
                           if age_lookup else "Инструкции найдены, но подходящий фрагмент извлечь не удалось.")
                return stop("Поиск", "В проверенных инструкциях нет подходящего фрагмента", message)
            return stop("Поиск", "Нет подходящего действующего фрагмента")
        if use_tool:
            tool_fragment = next((r for r in current if "Код формы" in r["text"]), None)
            if not tool_fragment:
                return stop("Проверка фрагмента", "Нет подходящего фрагмента каталога")
            value = call(use_tool, {"product": product}, lambda: asyncio.run(mcp_call(use_tool, product)))
            if isinstance(value, dict) and set(value) == {"result"}:
                value = value["result"]
            text = f"В выбранном варианте упаковки {product}: {value} таблеток." if use_tool == "pack_size" else f"Код формы RxCUI: {value['code']}. Строка: {value['row']}."
            answer = f"{text} [{tool_fragment['id']}]"
        else:
            candidates = [r for r in current if "Действующее вещество" in r["text"]]
            # Give the cloud model only the matched fragments and a reconstructed query.
            answer = compose_answer("Какое действующее вещество содержит " + product + "?", candidates) if candidates else None
            if not answer:
                return stop("Проверка фрагмента", "Нет подтверждённого ответа о составе")
        if not check_citations(answer, current):
            return stop("Проверка ссылок", "Ссылка не входит в действующую выдачу")
        return stop("Проверка ссылок", "Ответ подтверждён", answer)
    except PermissionError:
        return stop("Права инструментов", "Требуется разрешение на поиск в DailyMed", "", True)
    except Exception:
        return stop("Выполнение", "Инструмент недоступен или достигнут лимит шагов", "Справочный поиск остановлен.")
