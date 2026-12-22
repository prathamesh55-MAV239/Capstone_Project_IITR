"""Offline Streamlit care desk console for Airtel Care and Retention Desk (Part E4)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from guards import guard
from mock_llm import FALLBACK, REFUSAL
from rag import ChunkStore

BASE_DIR = Path(__file__).resolve().parent


@st.cache_resource
def load_console_resources() -> tuple[ChunkStore, dict]:
    choice = json.loads((BASE_DIR / "outputs" / "rag_choice.json").read_text(encoding="utf-8"))
    articles = pd.read_csv(BASE_DIR / "data" / "kb_articles.csv", dtype=str, keep_default_na=False)
    store = ChunkStore(articles, choice["strategy"])
    return store, choice


def main() -> None:
    st.set_page_config(page_title="Airtel Care Desk", layout="centered")
    st.title("Airtel Care Desk")
    st.caption("Offline grounded support console (synthetic data & deterministic stand-in models).")

    store, choice = load_console_resources()
    if "history" not in st.session_state:
        st.session_state.history = []

    question = st.text_input("Ask the care desk", key="question")
    if st.button("Ask", key="ask"):
        decision = guard(question)
        if decision != "allow":
            outcome = f"Blocked: {decision}"
            st.warning(outcome)
        else:
            answer = store.answer(
                question,
                k=int(choice["k"]),
                threshold=float(choice["threshold"]),
                bare=False,
            )
            outcome = answer
            if answer in (FALLBACK, REFUSAL):
                st.error(answer)
            else:
                st.success(answer)
        st.session_state.history.append({"question": question, "outcome": outcome})

    st.sidebar.markdown("### Session History")
    for idx, entry in enumerate(st.session_state.history, start=1):
        st.sidebar.markdown(f"**{idx}.** {entry['question']}\n\n{entry['outcome']}")
        st.sidebar.divider()


if __name__ == "__main__":
    main()
