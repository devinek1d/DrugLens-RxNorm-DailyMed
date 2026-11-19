"""Three MCP transports and a JSON-RPC packet inspector."""
from __future__ import annotations

import json
from typing import Any

import streamlit as st

from mcp_lab.client import SOURCES, DEFAULTS, invoke, parsed_result, sanitize_arguments


st.set_page_config(page_title="DrugLens | MCP инструменты", page_icon="🧮", layout="wide")
st.title("Клинические инструменты")
st.caption("Выберите MCP-сервер, откройте инструмент и посмотрите, какие сообщения передаются по протоколу.")


@st.cache_data(ttl=300, show_spinner=False)
def discover(source: str) -> dict:
    return invoke(source)


@st.cache_data(ttl=900, show_spinner=False)
def external_call(tool_name: str, args_json: str) -> dict:
    return invoke("external", tool_name, json.loads(args_json))


def field(key: str, spec: dict, required: bool) -> Any:
    label = spec.get("title") or key.replace("_", " ")
    description = spec.get("description", "")
    kind = spec.get("type", "string")
    default = spec.get("default", DEFAULTS.get(key))
    if "enum" in spec:
        values = list(spec["enum"])
        return st.selectbox(label, values, index=values.index(default) if default in values else 0,
                            help=description, key=f"mcp_{key}")
    if kind == "boolean":
        return st.checkbox(label, value=bool(default), help=description, key=f"mcp_{key}")
    if kind in {"integer", "number"}:
        lower = spec.get("minimum", spec.get("exclusiveMinimum"))
        upper = spec.get("maximum", spec.get("exclusiveMaximum"))
        if lower is not None and "exclusiveMinimum" in spec:
            lower = lower + (1 if kind == "integer" else 0.01)
        if upper is not None and "exclusiveMaximum" in spec:
            upper = upper - (1 if kind == "integer" else 0.01)
        if default is None:
            default = lower if lower is not None else 0
        if lower is not None:
            default = max(default, lower)
        if upper is not None:
            default = min(default, upper)
        if kind == "integer":
            return st.number_input(label, value=int(default), min_value=int(lower) if lower is not None else None,
                                   max_value=int(upper) if upper is not None else None, step=1,
                                   help=description, key=f"mcp_{key}")
        return st.number_input(label, value=float(default), min_value=float(lower) if lower is not None else None,
                               max_value=float(upper) if upper is not None else None, step=0.1,
                               help=description, key=f"mcp_{key}")
    if kind == "array":
        value = st.text_input(label + " · через запятую", value="", help=description, key=f"mcp_{key}")
        return [piece.strip() for piece in value.split(",") if piece.strip()] if value.strip() else None
    if kind == "object":
        return st.text_area(label + " · JSON", value="{}", help=description, key=f"mcp_{key}")
    return st.text_input(label + (" *" if required else ""), value=str(default or ""),
                         help=description, key=f"mcp_{key}")


source = st.radio("Источник MCP", list(SOURCES), format_func=lambda x: SOURCES[x], horizontal=True)
if source == "external":
    st.caption("Публичный сервер openFDA из каталога Glama · Streamable HTTP · данные FDA")

try:
    with st.spinner("Получаем tools/list от MCP-сервера…"):
        inventory = discover(source)
except Exception as exc:
    st.error(f"Не удалось подключиться к MCP-серверу: {exc}")
    st.stop()

tools = inventory["tools"]
st.caption(f"Доступно инструментов: {len(tools)} · версия протокола: {inventory['protocol_version']}")
query = st.text_input("Поиск инструмента", placeholder="Например, кальций, Glasgow, label, FDA")
matching = [t for t in tools if query.casefold() in f"{t['name']} {t['title']} {t['description']}".casefold()]
if not matching:
    st.info("По этому запросу инструменты не найдены.")
    st.stop()
chosen_name = st.selectbox("Инструмент", [t["name"] for t in matching],
                           format_func=lambda name: next(f"{t['title']} · {name}" for t in matching if t["name"] == name))
chosen = next(t for t in matching if t["name"] == chosen_name)
st.caption(chosen["description"])

with st.form(f"args_{source}_{chosen_name}"):
    schema = chosen["input_schema"]
    raw = {}
    properties = schema.get("properties", {})
    columns = st.columns(2)
    for i, (key, spec) in enumerate(properties.items()):
        with columns[i % 2]:
            raw[key] = field(key, spec, key in schema.get("required", []))
    submitted = st.form_submit_button("Выполнить через MCP", type="primary")

if submitted:
    for key, spec in properties.items():
        if spec.get("type") == "object" and isinstance(raw.get(key), str):
            try:
                raw[key] = json.loads(raw[key])
            except ValueError:
                st.error(f"Поле {key}: некорректный JSON")
                st.stop()
    args, warnings = sanitize_arguments(schema, raw)
    if warnings:
        for warning in warnings:
            st.warning(warning)
    else:
        try:
            with st.spinner("MCP-сервер выполняет инструмент…"):
                if source == "external":
                    run = external_call(chosen_name, json.dumps(args, sort_keys=True, ensure_ascii=False))
                else:
                    run = invoke(source, chosen_name, args)
            st.session_state["mcp_last_run"] = run
            st.session_state["mcp_last_tool"] = chosen_name
        except Exception as exc:
            st.error(f"Ошибка вызова инструмента: {exc}")

run = st.session_state.get("mcp_last_run")
if run and run.get("source") == source:
    answer = run.get("answer") or {}
    data = parsed_result(answer)
    st.divider()
    st.subheader("Результат")
    if answer.get("isError") or answer.get("is_error"):
        st.error("Сервер вернул ошибку инструмента. Подробности — в ответе JSON-RPC ниже.")
    if "value" in data:
        st.metric(st.session_state.get("mcp_last_tool", "Значение"), f"{data['value']} {data.get('unit', '')}")
        status = data.get("status", "")
        if any(word in status.lower() for word in ("тяжёл", "ожирен")):
            st.error(status)
        elif any(word in status.lower() for word in ("умерен", "выше", "ниже", "лёгк")):
            st.warning(status)
        else:
            st.success(status)
        if data.get("components"):
            st.json(data["components"])
        st.write(data.get("explanation", ""))
        if data.get("source"):
            st.link_button("Первоисточник методики", data["source"])
    else:
        if source == "external" and st.session_state.get("mcp_last_tool") == "openfda_get_drug_label" and data.get("results"):
            st.caption(f"Инструкций по запросу: {data.get('totalResults', '?')} · показано: {data.get('shown', len(data['results']))}")
            for record in data["results"]:
                meta = record.get("openfda", {})
                brand = ", ".join(meta.get("brand_name", [])[:2]) or "Инструкция FDA"
                generic = ", ".join(meta.get("generic_name", [])[:2])
                st.markdown(f"**{brand}**" + (f" · {generic}" if generic else ""))
                st.caption(f"SETID: {record.get('set_id', 'не указан')} · дата: {record.get('effective_time', 'не указана')}")
                for section, content in record.items():
                    if section in {"openfda", "set_id", "id", "effective_time", "version"}:
                        continue
                    if isinstance(content, list) and content:
                        st.markdown(f"**{section}**")
                        st.text_area("Текст инструкции FDA", str(content[0])[:5000], height=220, disabled=True,
                                     key=f"fda_{record.get('set_id', 'record')}_{section}")
                        if len(str(content[0])) > 5000:
                            st.caption("Показаны первые 5000 символов раздела.")
                if record.get("set_id"):
                    st.link_button("Исходная SPL-инструкция", f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={record['set_id']}")
            with st.expander("Полный ответ openFDA"):
                st.json(data, expanded=False)
        else:
            st.json(data if data else answer, expanded=False)
    if source == "external":
        st.link_button("Описание набора данных FDA", "https://open.fda.gov/apis/drug/label/")
    with st.expander("Инспектор JSON-RPC · фактические пакеты", expanded=False):
        st.caption("Сообщения перехвачены между MCP SDK и транспортом. Показаны initialize, tools/list и tools/call с ответами.")
        for event in run.get("trace", []):
            packet = event["packet"]
            name = packet.get("method") or ("response" if "result" in packet else "error")
            st.markdown(f"**{event['direction']} · {name}**")
            st.code(json.dumps(packet, ensure_ascii=False, indent=2), language="json")

st.caption("Учебные расчёты и данные открытых баз не заменяют оценку врача. Отсутствие записи в источнике не доказывает безопасность сочетания препаратов.")
