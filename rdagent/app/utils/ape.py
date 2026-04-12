"""
This is the preliminary version of the APE (Automated Prompt Engineering).
"""

import pickle
from pathlib import Path

from rdagent.log.conf import LOG_SETTINGS


def get_llm_qa(file_path: Path):
    data_flt = []
    with open(file_path, "rb") as f:
        data = pickle.load(f)
        print(len(data))
        for item in data:
            if "debug_llm" in item["tag"]:
                data_flt.append(item)
    return data_flt


def main(file_path: Path | None = None) -> None:
    target = file_path or Path(LOG_SETTINGS.trace_path) / "debug_llm.pkl"
    llm_qa = get_llm_qa(target)
    print(len(llm_qa))
    if not llm_qa:
        print("No debug_llm records found.")
        return

    print(llm_qa[0])

    # Delay LLM/backend imports until interactive execution time.
    from rdagent.oai.llm_utils import APIBackend
    from rdagent.utils.agent.tpl import T

    api = APIBackend()

    for qa in llm_qa:
        system_prompt = T(".prompts:ape.system").r()
        user_prompt = T(".prompts:ape.user").r(
            system=qa["obj"].get("system", ""),
            user=qa["obj"]["user"],
            answer=qa["obj"]["resp"],
        )
        analysis_result = api.build_messages_and_create_chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        print("=" * 60)
        print(analysis_result)
        yes = input("Do you want to continue? (y/n)")
        if yes.strip().lower() not in {"y", "yes"}:
            break


if __name__ == "__main__":
    main()
