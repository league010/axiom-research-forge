# %%
import json
from pathlib import Path

import streamlit as st

from rdagent.log.ui.conf import UI_SETTING
from rdagent.utils.repo.diff import generate_diff_from_dict


def main() -> None:
    aide_path = UI_SETTING.aide_path
    if not Path(aide_path).exists():
        st.error(f"Path {aide_path} does not exist, set it by `UI_AIDE_PATH`")
        st.stop()

    journals = sorted(str(i) for i in Path(aide_path).rglob("**/filtered_journal.json"))
    left, right = st.columns([1, 4])

    with left:
        default = 0
        query_jnp = st.query_params.get("jnp")
        preferred = f"{aide_path}/{query_jnp}/logs/filtered_journal.json" if query_jnp else None
        if preferred in journals:
            default = journals.index(preferred)

        selected = st.radio(
            "Select Journal",
            options=journals,
            index=default,
            format_func=lambda x: str(x).split("/")[-3],
        )
        journal_path = Path(selected)

    with journal_path.open("r") as f:
        data = json.load(f)

    node_map = {node["id"]: node for node in data["nodes"]}
    with right:
        st.header("AIDE trace", divider="rainbow")
        st.subheader(journal_path)
        for child_id, parent_id in data["node2parent"].items():
            parent = node_map[parent_id]
            child = node_map[child_id]
            diff_lines = generate_diff_from_dict({"aide.py": parent["code"]}, {"aide.py": child["code"]})

            with st.expander(f"Node {parent_id} -> {child_id}"):
                st.markdown(f"## Parent ({parent['metric']['value']}) Analysis")
                st.code(parent["analysis"], wrap_lines=True)
                st.markdown(f"## Child ({child['metric']['value']}) Plan")
                st.code(child["plan"], wrap_lines=True)
                st.markdown("## Diff")
                st.code("".join(diff_lines), language="diff", wrap_lines=True)


if __name__ == "__main__":
    main()

# %%
