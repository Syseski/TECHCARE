"""
Backward-chaining inference engine + explanation facility
PC fault-diagnosis expert system (Cannot Turn On / No Display / Overheating)

Three parts in this file
  1. KnowledgeBase  - reads the rule sheet (.xlsx / .tsv / .csv) and converts the
                      question-tree (R1..Rn -> C1..Cn) into IF-THEN rules.
  2. InferenceEngine - goal-driven (backward) chaining: pick a hypothesis (diagnosis),
                      find the rules that conclude it, check each condition against known
                      facts, and ask the user only when a fact is missing.
  3. Explainer      - WHY (why is this question asked?) and HOW (how was the conclusion
                      reached?), plus ruled-out hypotheses and supporting sources.

The engine never prints anything. It asks questions through a callback, so the same
engine can be plugged into the command-line UI (run_diagnosis.py) or a GUI.
"""
from __future__ import annotations

import csv
import os
import textwrap
from dataclasses import dataclass
from typing import Callable, Optional

YES, NO = "yes", "no"

REQUIRED_COLUMNS = [
    "Rule_ID", "Question", "Option_Yes_Text", "Next_If_Yes",
    "Option_No_Text", "Next_If_No", "Diagnosis_Cause", "Solution",
]


class KnowledgeBaseError(Exception):
    pass


# --------------------------------------------------------------------------- #
# 1. KNOWLEDGE BASE   (Layer 1)                                                        #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Question: #store 1 row of the sheet in strcutured form
    qid: str
    text: str
    yes_text: str
    yes_next: str
    no_text: str
    no_next: str

    def option_text(self, answer: str) -> str:
        return self.yes_text if answer == YES else self.no_text

    def next_node(self, answer: str) -> str:
        return self.yes_next if answer == YES else self.no_next


@dataclass(frozen=True)
class Diagnosis:
    did: str
    cause: str
    solution: str


@dataclass(frozen=True)
class Rule:
    """IF q1=a1 AND q2=a2 ... THEN goal.  conditions = ((qid, 'yes'|'no'), ...)"""
    rid: str
    goal: str
    conditions: tuple


def _to_dicts(rows): #read rules from excel  
    header = [h.strip().replace(" ", "_") for h in rows[0]]
    idx = {h: header.index(h) for h in REQUIRED_COLUMNS}
    out = []
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue
        out.append({h: (r[i].strip() if i < len(r) else "") for h, i in idx.items()})
    return out


def _read_rule_sheet(path: str, sheet: Optional[str] = None): #read rules from excel
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as e:
            raise KnowledgeBaseError("Reading .xlsx needs openpyxl: pip install openpyxl") from e
        wb = load_workbook(path, read_only=True, data_only=True)
        candidates = [wb[sheet]] if sheet else wb.worksheets
        for ws in candidates:
            rows = [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]
            if rows:
                header = [h.strip().replace(" ", "_") for h in rows[0]]
                if all(c in header for c in REQUIRED_COLUMNS):
                    return _to_dicts(rows)
        raise KnowledgeBaseError("No sheet with the columns: " + ", ".join(REQUIRED_COLUMNS))
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = "\t" if sample.count("\t") >= sample.count(",") else ","
        rows = list(csv.reader(f, delimiter=delim))
    header = [h.strip().replace(" ", "_") for h in rows[0]]
    if not all(c in header for c in REQUIRED_COLUMNS):
        raise KnowledgeBaseError("File is missing columns: " + ", ".join(REQUIRED_COLUMNS))
    return _to_dicts(rows)


class KnowledgeBase: #decide wjether each row is a question or diagnosis, then build project
    def __init__(self, questions, diagnoses, start: Optional[str] = None):
        self.questions = {q.qid: q for q in questions}
        self.diagnoses = {d.did: d for d in diagnoses}
        self.start = start or questions[0].qid
        problems = self.validate()
        if problems:
            raise KnowledgeBaseError("Knowledge base problems:\n  - " + "\n  - ".join(problems))
        self.rules = self._derive_rules()
        self._by_goal = {}
        for r in self.rules:
            self._by_goal.setdefault(r.goal, []).append(r)

#decide whether each row is a question or diagnosis, then build project
    @classmethod
    def from_file(cls, path: str, sheet: Optional[str] = None) -> "KnowledgeBase":
        questions, diagnoses = [], []
        for row in _read_rule_sheet(path, sheet):
            if row["Question"]:
                questions.append(Question(
                    row["Rule_ID"], row["Question"], row["Option_Yes_Text"],
                    row["Next_If_Yes"], row["Option_No_Text"], row["Next_If_No"]))
            elif row["Diagnosis_Cause"]:
                diagnoses.append(Diagnosis(row["Rule_ID"], row["Diagnosis_Cause"], row["Solution"]))
        if not questions or not diagnoses:
            raise KnowledgeBaseError("Sheet has no questions or no diagnoses.")
        return cls(questions, diagnoses)

    #to check for duplicate data, missing values
    def validate(self):
        errs = []
        both = set(self.questions) & set(self.diagnoses)
        if both:
            errs.append(f"IDs used as both question and diagnosis: {sorted(both)}")
        for q in self.questions.values():
            for nxt in (q.yes_next, q.no_next):
                if nxt not in self.questions and nxt not in self.diagnoses:
                    errs.append(f"{q.qid}: next node '{nxt}' does not exist")
        seen, stack = set(), [self.start]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            if n in self.questions:
                stack += [self.questions[n].yes_next, self.questions[n].no_next]
        unreachable = (set(self.questions) | set(self.diagnoses)) - seen
        if unreachable:
            errs.append(f"Unreachable from {self.start}: {sorted(unreachable)}")
        return errs

    # convert question tree into rules by going thru every yes/no from rule 1
    def _derive_rules(self):
        rules, counter = [], {}

        def walk(qid, path):
            if qid in {p[0] for p in path}:
                raise KnowledgeBaseError(f"Loop in question flow at {qid}")
            q = self.questions[qid]
            for ans in (YES, NO):
                nxt, step = q.next_node(ans), path + [(qid, ans)]
                if nxt in self.diagnoses:
                    counter[nxt] = counter.get(nxt, 0) + 1
                    rules.append(Rule(f"RULE-{nxt}-{counter[nxt]}", nxt, tuple(step)))
                else:
                    walk(nxt, step)

        walk(self.start, [])
        return rules

# return rules that can prove a given diagnosis/goal
    def rules_for(self, goal: str):
        return self._by_goal.get(goal, [])


# --------------------------------------------------------------------------- #
# 2. INFERENCE ENGINE (Layer 2/backward chaining)                                     #
# --------------------------------------------------------------------------- #
@dataclass
class WhyContext: #holds the goal, rule and condition
    """What the engine is doing at the moment it needs to ask a question."""
    goal: str
    rule: Rule
    step: int  # index of the condition being established


@dataclass
class FactRecord: #stores each answered question woth Q number
    qid: str
    answer: str
    order: int      # Q-number shown to the user
    goal: str       # hypothesis being tested when it was asked
    rule_id: str


@dataclass
class Rejection: #stores rules that failed
    rule: Rule
    step: int
    qid: str
    expected: str
    actual: str
    from_memory: bool  # True = contradicted by an earlier answer, no question needed


@dataclass
class Result: #stores the final result of the diagnosis
    status: str                    # 'confirmed' | 'rejected' | 'unresolved'
    goal: Optional[str]
    rule: Optional[Rule]
    facts: list
    rejections: list
    goals_tried: list

    @property
    def questions_asked(self):
        return len(self.facts)


AskFn = Callable[[Question, WhyContext, list], str]

# set up working memory (facts) and the logs
class InferenceEngine:
    def __init__(self, kb: KnowledgeBase, ask: AskFn):
        self.kb, self.ask = kb, ask
        self.facts: dict = {}
        self.fact_log: list = []
        self.rejections: list = []
        self.goals_tried: list = []

# go thru every condition one by one, if facts are known, compare them, if unknown, ask the user
    def _establish(self, rule: Rule) -> bool: 
        """Check every condition of a rule. Known fact -> compare. Unknown -> ask."""
        for i, (qid, expected) in enumerate(rule.conditions):
            if qid in self.facts:
                if self.facts[qid] != expected:
                    self.rejections.append(
                        Rejection(rule, i, qid, expected, self.facts[qid], from_memory=True))
                    return False
                continue
            answer = self.ask(self.kb.questions[qid], WhyContext(rule.goal, rule, i), list(self.fact_log))
            self.facts[qid] = answer
            self.fact_log.append(FactRecord(qid, answer, len(self.fact_log) + 1, rule.goal, rule.rid))
            if answer != expected:
                self.rejections.append(Rejection(rule, i, qid, expected, answer, from_memory=False))
                return False
        return True

# try each rule that concludes the goal, return the first one that succeeds
    def prove(self, goal: str) -> Optional[Rule]:
        """Backward step: try every rule that concludes `goal`."""
        self.goals_tried.append(goal)
        for rule in self.kb.rules_for(goal):
            if self._establish(rule):
                return rule
        return None

# package the final result into a Result object, including facts, rejections, and goals tried
    def _result(self, status, goal, rule) -> Result:
        return Result(status, goal, rule, list(self.fact_log),
                      list(self.rejections), list(self.goals_tried))

# try each possible diagnosis in turn until one is proved
    def diagnose(self, goals=None) -> Result:
        """Auto mode: test each possible diagnosis in turn until one is proved."""
        for goal in (goals or list(self.kb.diagnoses)):
            if goal in self.goals_tried:
                continue
            rule = self.prove(goal)
            if rule:
                return self._result("confirmed", goal, rule)
        return self._result("unresolved", None, None)

# check for a specific diagnosis, return confirmed/rejected
    def test_hypothesis(self, goal: str) -> Result:
        """User/system suspects one specific cause: check only that one."""
        if goal not in self.kb.diagnoses:
            raise KeyError(f"Unknown diagnosis '{goal}'")
        rule = self.prove(goal)
        return self._result("confirmed" if rule else "rejected", goal, rule)


# --------------------------------------------------------------------------- #
# 3. EXPLANATION FACILITY (Layer 3)                                                   #
# --------------------------------------------------------------------------- #
# link each to the HP/DELL/ASUS articles that support it
SOURCE_MAP = {
    "C2": ["DELL-01", "ASUS-01"], "C3": ["HP-01", "DELL-01"], "C4": ["DELL-01"],
    "C5": ["HP-01", "DELL-01"], "C6": ["HP-02", "ASUS-02"], "C7": ["HP-02"],
    "C8": ["DELL-02", "HP-02"], "C9": ["ASUS-02"], "C10": ["DELL-01"],
    "C11": ["ASUS-01"], "C12": ["DELL-01", "ASUS-01"], "C14": ["DELL-01", "ASUS-01"],
    "C15": ["HP-03", "DELL-03", "ASUS-03"], "C16": ["DELL-03"], "C17": ["DELL-03"],
    "C18": ["DELL-03"], "C19": ["DELL-03", "ASUS-03"], "C20": ["ASUS-03"],
    "C21": ["DELL-03"], "C22": ["ASUS-03", "DELL-03", "HP-03"],
}
SOURCE_TITLES = {
    "HP-01": "HP - Computer does not turn on, start, or boot",
    "HP-02": "HP - Computer starts but the screen remains blank",
    "HP-03": "HP Desktop - Reduce heat inside the computer",
    "DELL-01": "Dell - Computer Won't Turn On: Troubleshoot Power Issues",
    "DELL-02": "Dell - Computer Turns On But No Display",
    "DELL-03": "Dell - Stop Overheating, Fan Noise, and Shut Down Issues",
    "ASUS-01": "ASUS - Battery not supplying power/charging",
    "ASUS-02": "ASUS - Boot Failure or No Display After Boot",
    "ASUS-03": "ASUS - Overheating and Fan issues",
}

W = 92

# formatting
def _wrap(prefix: str, text: str, cont: Optional[str] = None) -> str:
    cont = " " * len(prefix) if cont is None else cont
    return textwrap.fill(text, width=W, initial_indent=prefix, subsequent_indent=cont)

# answers questions
class Explainer: 
    def __init__(self, kb: KnowledgeBase):
        self.kb = kb

# formatting
    def _cond(self, qid, ans):
        q = self.kb.questions[qid]
        return f"[{qid}] {q.text}  =  {q.option_text(ans)}"

    # answers WHY questions
    def why(self, ctx: WhyContext, fact_log: list) -> str:
        kb, known = self.kb, {f.qid: f for f in fact_log}
        L = ["WHY AM I ASKING THIS?",
             _wrap("  Hypothesis being tested : ", f"[{ctx.goal}] {kb.diagnoses[ctx.goal].cause}"),
             f"  Rule being tried        : {ctx.rule.rid}", "  IF"]
        for i, (qid, ans) in enumerate(ctx.rule.conditions):
            if i == ctx.step:
                mark = "<-- needed now, not known yet"
            elif qid in known:
                mark = f"(known: your answer to Q{known[qid].order})"
            else:
                mark = "(still to be checked)"
            L.append(_wrap(f"   {'AND' if i else '   '} {i + 1}. ", self._cond(qid, ans)))
            L.append(f"          {mark}")
        L.append(_wrap("  THEN ", f"the cause is: {kb.diagnoses[ctx.goal].cause}"))
        qid, ans = ctx.rule.conditions[ctx.step]
        L.append("")
        L.append(_wrap("  Reason: ", (
            f"To prove this hypothesis every condition of the rule must be true. Condition "
            f"{ctx.step + 1} of {len(ctx.rule.conditions)} is not known yet, so I must ask you. "
            f"If your answer is \"{kb.questions[qid].option_text(ans)}\" the rule stays alive; "
            f"otherwise I drop this rule and move to the next rule or hypothesis.")))
        return "\n".join(L)

    # answers HOW questions
    def how(self, result: Result) -> str:
        if result.status != "confirmed":
            return self.not_confirmed(result)
        kb, rule = self.kb, result.rule
        order = {f.qid: f.order for f in result.facts}
        d = kb.diagnoses[result.goal]
        L = ["HOW THE SYSTEM REACHED THIS CONCLUSION",
             _wrap("  Conclusion : ", f"[{d.did}] {d.cause}"),
             f"  Rule fired : {rule.rid}   (backward chaining: goal -> rule -> conditions -> facts)",
             "  IF"]
        for i, (qid, ans) in enumerate(rule.conditions):
            L.append(_wrap(f"   {'AND' if i else '   '} ", self._cond(qid, ans)))
            L.append(f"           -> TRUE, you answered this in Q{order[qid]}")
        L.append(_wrap("  THEN ", f"[{d.did}] {d.cause}"))
        L += ["", _wrap("  In plain words: ", f"All {len(rule.conditions)} conditions of {rule.rid} are "
                        f"true for your answers, so the rule fires and the system concludes: {d.cause}."), ""]
        srcs = SOURCE_MAP.get(d.did, [])
        if srcs:
            L.append("  Supporting sources:")
            L += [f"    - {s}: {SOURCE_TITLES.get(s, '')}" for s in srcs]
        else:
            L.append("  Supporting sources: none mapped for this diagnosis.")
        return "\n".join(L)

# handles error cases such as hypothesis rejected/no rule matched
    def not_confirmed(self, result: Result) -> str:
        if result.status == "rejected":
            r = result.rejections[-1]
            q = self.kb.questions[r.qid]
            return "\n".join([
                "HYPOTHESIS REJECTED",
                _wrap("  Tested : ", f"[{result.goal}] {self.kb.diagnoses[result.goal].cause}"),
                _wrap("  Because: ", f"[{r.qid}] {q.text} needs to be \"{q.option_text(r.expected)}\", "
                      f"but the answer is \"{q.option_text(r.actual)}\"."),
            ])
        return ("NO DIAGNOSIS REACHED\n  No rule in the knowledge base matches your answers. "
                "Please check the knowledge base or contact support.")

# list other causes that were tested and dropped, with the first failing condition for each goal
    def ruled_out(self, result: Result) -> str:
        """Why each other hypothesis was dropped (first failing condition per goal)."""
        L = ["OTHER CAUSES THAT WERE TESTED AND RULED OUT",
             "  (causes not listed were never needed: your answers proved the conclusion first)"]
        shown = set()
        for rej in result.rejections:
            if rej.rule.goal in shown or rej.rule.goal == result.goal:
                continue
            others = [x for x in result.rejections if x.rule.goal == rej.rule.goal]
            if len(others) < len(self.kb.rules_for(rej.rule.goal)):
                continue  # not every rule of that goal was eliminated
            shown.add(rej.rule.goal)
            q = self.kb.questions[rej.qid]
            L.append(_wrap(f"  [X] {rej.rule.goal} ",
                           f"{self.kb.diagnoses[rej.rule.goal].cause}: needs \"{q.option_text(rej.expected)}\" "
                           f"for {rej.qid}, but you said \"{q.option_text(rej.actual)}\"."))
        return "\n".join(L) if len(L) > 2 else "No other hypotheses were tested."

# list all user's answer in order
    def answers(self, result: Result) -> str:
        L = ["YOUR ANSWERS (facts in working memory)"]
        for f in result.facts:
            q = self.kb.questions[f.qid]
            L.append(_wrap(f"  Q{f.order}. ", f"[{f.qid}] {q.text}  ->  {q.option_text(f.answer)}"))
        return "\n".join(L)

# retuen explaination as plain data
    def to_dict(self, result: Result) -> dict:
        """Structured output so a GUI/web result page can render the same explanation."""
        kb = self.kb
        out = {"status": result.status, "questions_asked": result.questions_asked}
        if result.status == "confirmed":
            d, order = kb.diagnoses[result.goal], {f.qid: f.order for f in result.facts}
            out.update(
                diagnosis_id=d.did, diagnosis=d.cause, solution=d.solution, rule_id=result.rule.rid,
                supporting_conditions=[{"id": q, "question": kb.questions[q].text,
                                        "answer": kb.questions[q].option_text(a), "asked_as": f"Q{order[q]}"}
                                       for q, a in result.rule.conditions],
                sources=[{"id": s, "title": SOURCE_TITLES.get(s, "")} for s in SOURCE_MAP.get(d.did, [])])
        return out