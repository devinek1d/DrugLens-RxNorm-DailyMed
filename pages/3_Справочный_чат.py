"""Streamlit entry point for the final DrugLens reference chat."""
import json
import streamlit as st
from final_lab.harness import catalog, run
from final_lab.rag import build_index, load_documents

st.set_page_config(page_title="DrugLens · Справочный чат", layout="wide")
st.title("Справочный чат DrugLens")
docs = [doc for doc in load_documents() if doc["active"]]
st.caption(f"В локальной базе {len(docs)} препаратов из DailyMed.")
with st.sidebar.expander("Препараты в базе"):
    for doc in sorted(docs, key=lambda item: item["product"].casefold()):
        st.markdown(f"[{doc['product']}]({doc['url']})")
SEARCH_LEVELS = {
    "1. Очень широкий": 0.05,
    "2. Широкий": 0.10,
    "3. Обычный": 0.15,
    "4. Строгий": 0.30,
    "5. Очень строгий": 0.50,
}
search_level = st.sidebar.selectbox(
    "Точность поиска", list(SEARCH_LEVELS), index=2,
    help="Широкий поиск допускает больше совпадений. Строгий пропускает только более близкие фрагменты.",
)
threshold = SEARCH_LEVELS[search_level]
top_k = st.sidebar.slider("Показывать фрагментов", 1, 5, 5)
with st.sidebar.expander("Каталог скиллов"):
    st.json(catalog())

def index():
    if "final_index" not in st.session_state:
        st.session_state["final_index"] = build_index()
    return st.session_state["final_index"]

history = st.session_state.setdefault("final_history", [])
question = st.chat_input("Например, какое действующее вещество в метформине?")
if question:
    st.session_state.pop("final_pending", None)
    with st.spinner("Поиск по базе"):
        try:
            result = run(question, index, threshold, top_k)
            history.append((question, result))
            if result["pending"]:
                st.session_state["final_pending"] = (question, threshold, top_k)
        except Exception:
            st.error("Векторный индекс недоступен. Проверьте загрузку модели эмбеддингов.")

if "final_pending" in st.session_state:
    if st.button("Разрешить поиск в DailyMed"):
        saved_question, saved_threshold, saved_top_k = st.session_state.pop("final_pending")
        resumed = run(saved_question, index, saved_threshold, saved_top_k, approved=True, resume=history[-1][1])
        history[-1] = (saved_question, resumed)
        st.rerun()

with st.sidebar.expander("Трасса всей сессии"):
    session_trace = "\n".join(
        json.dumps({"request": request, **row}, ensure_ascii=False)
        for request, (_, result) in enumerate(history, start=1)
        for row in result["trace"]
    )
    if session_trace:
        st.caption("Поле request показывает порядковый номер запроса в чате.")
        st.download_button(
            "Скачать трассу всей сессии",
            session_trace + "\n",
            file_name="session_trace.jsonl",
            mime="application/x-ndjson",
            key="download_session_trace",
        )
        st.code(session_trace, language="json", height=300)
    else:
        st.caption("Трасса появится после первого запроса.")

for i, (prompt, result) in enumerate(history):
    with st.chat_message("user"):
        st.text(prompt)
    with st.chat_message("assistant"):
        if result["pending"]:
            st.info("В базе нет подходящего фрагмента. Разрешите поиск в DailyMed, чтобы продолжить.")
        if result["answer"]:
            st.text(result["answer"])
        st.caption(f"Остановка — {result['step']}. {result['reason']}")
        with st.expander("Найденные фрагменты"):
            if not result["found"]:
                st.caption("Подходящих фрагментов по этому препарату нет.")
            for item in result["found"]:
                status = "действующий" if item["active"] else "устаревший"
                score = f" · {item['score']:.3f}" if item["score"] is not None else ""
                st.text(f"{item['id']} · {item['source']} · версия {item['version']} · {status}{score}")
                if item.get("url"):
                    st.markdown(f"[Открыть источник фрагмента]({item['url']})")
                st.text(item["text"])
        for link in result["links"]:
            st.markdown(f"[{link['title']}]({link['url']})")
        with st.expander("Трасса JSONL"):
            trace = "\n".join(json.dumps(row, ensure_ascii=False) for row in result["trace"])
            st.code(trace, language="json")
            st.download_button("Скачать JSONL", trace, "trace.jsonl", key=f"trace_{i}")
