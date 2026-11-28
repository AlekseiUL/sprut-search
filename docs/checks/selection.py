"""Score the installed selector on authored, fixed titles and single-passage alternatives."""
import json
from pathlib import Path

from sprut_search import interpret


def score(case):
    plan = interpret.plan(case["question"], case["hint"])
    titles = [case["positive"], *case["distractors"]]
    cards = [dict(kind="publication", title=title) for title in titles]
    selected = interpret.ranked(plan, cards)

    def accepts(key):
        passage = dict(text=case[key], locator="sec#results/p[1]", section="Results")
        return interpret.select_evidence(plan, cards[0], [passage]) is not None

    return dict(question=case["question"], relevant_card=cards[0] in selected,
                irrelevant_cards=sum(card in selected for card in cards[1:]),
                supported_passage=accepts("positive_passage"), wrong_condition=accepts("negative_passage"))


if __name__ == "__main__":
    cases = json.loads(Path(__file__).with_name("selection-control.json").read_text())
    print(json.dumps([score(case) for case in cases], indent=2))
