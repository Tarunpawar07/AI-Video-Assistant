from core.summarizer import build_chain, split_transcript


def extract(transcript, subject):
    chain = build_chain(
        f"Extract {subject}. Output one item per line, no numbering or headings. "
        "Use only explicit facts. If none, output exactly NONE."
    )
    items = {}
    for part in split_transcript(transcript):
        for line in chain.invoke({"text": part}).splitlines():
            line = line.strip().lstrip("-*• ")
            key = " ".join(line.casefold().split()).rstrip(".")
            if key and key != "none":
                items.setdefault(key, line)
    return "\n".join(f"{i}. {v}" for i, v in enumerate(items.values(), 1)) or "None found."


def extract_action_items(transcript):
    return extract(transcript, "action items with task, owner and deadline if stated")


def extract_key_decisions(transcript):
    return extract(transcript, "key decisions")


def extract_questions(transcript):
    return extract(transcript, "unresolved questions and follow-up topics")
