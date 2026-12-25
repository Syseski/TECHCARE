"""
Command-line interface for the backward-chaining diagnosis system.

  python run_diagnosis.py                    # auto diagnosis
  python run_diagnosis.py --hypothesis C15   # test one suspected cause first
  python run_diagnosis.py --list-causes      # show all possible diagnoses
  python run_diagnosis.py --kb my_rules.xlsx --sheet "Rules"

While a question is shown you can type:  1 / 2 (or y / n),  why,  quit
"""
import argparse
import os
import sys

from backward_chaining import (Explainer, InferenceEngine, KnowledgeBase,
                               KnowledgeBaseError, YES, NO)

BAR = "=" * 92
LINE = "-" * 92


class UserQuit(Exception):
    pass


def make_ask(explainer):
    counter = {"n": 0}

    def ask(question, ctx, fact_log):
        counter["n"] += 1
        print(f"\nQ{counter['n']}  {question.text}")
        print(f"     1) {question.yes_text}")
        print(f"     2) {question.no_text}")
        while True:
            try:
                raw = input("     Your answer (1/2, 'why', 'quit'): ").strip().lower()
            except EOFError:
                raise UserQuit()
            if raw in ("1", "y", "yes"):
                return YES
            if raw in ("2", "n", "no"):
                return NO
            if raw in ("why", "w", "?"):
                print("\n" + LINE + "\n" + explainer.why(ctx, fact_log) + "\n" + LINE)
            elif raw in ("quit", "q", "exit"):
                raise UserQuit()
            else:
                print("     Please type 1, 2, 'why' or 'quit'.")

    return ask


def show_result(kb, explainer, result):
    print("\n" + BAR + "\n  DIAGNOSIS RESULT\n" + BAR)
    if result.status == "confirmed":
        d = kb.diagnoses[result.goal]
        print(f"  Diagnosis : [{d.did}] {d.cause}")
        print(f"  Solution  : {d.solution}")
        print(f"  Questions answered: {result.questions_asked}\n")
        print(LINE + "\n" + explainer.how(result))
    else:
        print(explainer.not_confirmed(result))
    print(BAR)


def after_menu(explainer, result):
    while True:
        print("\n  [1] Why were the other causes ruled out?   [2] Show all my answers   [3] Finish")
        try:
            c = input("  Choose: ").strip()
        except EOFError:
            return
        if c == "1":
            print("\n" + explainer.ruled_out(result))
        elif c == "2":
            print("\n" + explainer.answers(result))
        elif c in ("3", "q", ""):
            return


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="Backward-chaining PC fault diagnosis")
    ap.add_argument("--kb", default=os.path.join(here, "knowledge_base.csv"), help="rule sheet (.xlsx/.tsv/.csv)")
    ap.add_argument("--sheet", help="sheet name (xlsx) - optional, auto-detected")
    ap.add_argument("--hypothesis", metavar="C#", help="test one suspected cause, e.g. C15")
    ap.add_argument("--list-causes", action="store_true")
    args = ap.parse_args()

    try:
        kb = KnowledgeBase.from_file(args.kb, args.sheet)
    except (KnowledgeBaseError, OSError) as e:
        sys.exit(f"Cannot load knowledge base: {e}")

    if args.list_causes:
        for d in kb.diagnoses.values():
            print(f"{d.did:4} {d.cause}")
        return

    explainer = Explainer(kb)
    engine = InferenceEngine(kb, make_ask(explainer))
    print(BAR + "\n  PC FAULT DIAGNOSIS - backward chaining with explanation\n" + BAR)
    print(f"  Knowledge base: {len(kb.questions)} questions, {len(kb.diagnoses)} diagnoses, "
          f"{len(kb.rules)} IF-THEN rules derived.\n  Tip: type 'why' at any question to see why it is asked.")

    try:
        if args.hypothesis:
            goal = args.hypothesis.upper()
            if goal not in kb.diagnoses:
                sys.exit(f"Unknown cause '{goal}'. Use --list-causes.")
            print(f"\n  Testing hypothesis [{goal}] {kb.diagnoses[goal].cause}")
            result = engine.test_hypothesis(goal)
            if result.status == "rejected":
                print("\n" + LINE + "\n" + explainer.how(result) + "\n" + LINE)
                print("\n  Continuing with a full diagnosis using what you already told me...")
                result = engine.diagnose()
        else:
            result = engine.diagnose()
        show_result(kb, explainer, result)
        after_menu(explainer, result)
    except (UserQuit, KeyboardInterrupt):
        print("\n  Session ended by user.")


if __name__ == "__main__":
    main()
