"""
Web adapter for the Backward-Chaining Inference Engine + Explanation Facility.
Replays known user answers through InferenceEngine so HTTP requests stay stateless
while preserving true goal-driven backward chaining, WHY explanations, HOW proofs,
ruled-out hypotheses, and official HP/Dell/ASUS source references.
"""
import os
from engines.backward_chaining import (
    Explainer,
    InferenceEngine,
    KnowledgeBase,
    YES,
    NO,
    SOURCE_MAP,
    SOURCE_TITLES,
)

KB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'knowledge_base.csv')
KB = KnowledgeBase.from_file(KB_PATH)
EXPLAINER = Explainer(KB)

# Pre-seed the top-level routing questions when user chooses a category card
CATEGORY_PRESETS = {
    'cannot-turn-on': {'R1': YES},
    'no-display': {'R1': NO, 'R8': YES},
    'overheating': {'R1': NO, 'R8': NO},
}

# Group diagnoses by category for UI hypothesis picker
CATEGORY_DIAGNOSES = {
    'cannot-turn-on': ['C1', 'C2', 'C3', 'C4', 'C6', 'C9', 'C10', 'C11', 'C12', 'C13', 'C14'],
    'no-display': ['C5', 'C6', 'C7', 'C8'],
    'overheating': ['C15', 'C16', 'C17', 'C18', 'C19', 'C20', 'C21', 'C22'],
}


class _NeedQuestion(Exception):
    def __init__(self, question, ctx, fact_log):
        self.question = question
        self.ctx = ctx
        self.fact_log = fact_log


def get_category_hypotheses(slug: str) -> list:
    dids = CATEGORY_DIAGNOSES.get(slug, list(KB.diagnoses.keys()))
    return [
        {'did': did, 'cause': KB.diagnoses[did].cause, 'solution': KB.diagnoses[did].solution}
        for did in dids
        if did in KB.diagnoses
    ]


def step_backward_chaining(slug: str, user_answers: dict, hypothesis: str = None) -> dict:
    """
    Replay known answers through the backward-chaining InferenceEngine.
    Returns either:
      - {'done': False, 'question': ..., 'why': ..., 'asked_log': ...}
      - {'done': True, 'result': ..., 'how_text': ..., 'ruled_out_text': ..., ...}
    """
    preset = CATEGORY_PRESETS.get(slug, {})
    combined_answers = dict(preset)
    combined_answers.update(user_answers)

    def web_ask(question, ctx, fact_log):
        if question.qid in combined_answers:
            return combined_answers[question.qid]
        raise _NeedQuestion(question, ctx, fact_log)

    engine = InferenceEngine(KB, web_ask)
    target_goals = CATEGORY_DIAGNOSES.get(slug, list(KB.diagnoses.keys()))

    rejected_hypothesis = None
    try:
        if hypothesis and hypothesis in KB.diagnoses:
            res = engine.test_hypothesis(hypothesis)
            if res.status == 'rejected':
                rejected_hypothesis = {
                    'did': hypothesis,
                    'cause': KB.diagnoses[hypothesis].cause,
                    'reason': EXPLAINER.not_confirmed(res),
                }
                res = engine.diagnose(goals=target_goals)
        else:
            res = engine.diagnose(goals=target_goals)
    except _NeedQuestion as need:
        q = need.question
        ctx = need.ctx
        known = {f.qid: f for f in need.fact_log}
        conditions_view = []
        for i, (qid, expected_ans) in enumerate(ctx.rule.conditions):
            cq = KB.questions[qid]
            if i == ctx.step:
                state = 'needed'
            elif qid in known:
                state = 'known'
            else:
                state = 'pending'
            conditions_view.append({
                'qid': qid,
                'text': cq.text,
                'expected': cq.option_text(expected_ans),
                'state': state,
            })

        # Filter out auto-preset questions from user-visible answered trail
        user_answered = [
            {
                'qid': f.qid,
                'text': KB.questions[f.qid].text,
                'answer': f.answer,
                'answer_label': KB.questions[f.qid].option_text(f.answer),
            }
            for f in need.fact_log
            if f.qid not in preset
        ]

        return {
            'done': False,
            'question': {
                'qid': q.qid,
                'text': q.text,
                'yes_text': q.yes_text,
                'no_text': q.no_text,
                'yes_next': q.yes_next,
                'no_next': q.no_next,
            },
            'why': {
                'goal_id': ctx.goal,
                'goal_cause': KB.diagnoses[ctx.goal].cause,
                'rule_id': ctx.rule.rid,
                'step': ctx.step + 1,
                'total_conditions': len(ctx.rule.conditions),
                'conditions': conditions_view,
                'raw_text': EXPLAINER.why(ctx, need.fact_log),
            },
            'user_answered': user_answered,
            'rejected_hypothesis': rejected_hypothesis,
        }

    # Diagnosis finished!
    structured = EXPLAINER.to_dict(res)
    ruled_out_items = []
    shown = set()
    for rej in res.rejections:
        if rej.rule.goal in shown or rej.rule.goal == res.goal:
            continue
        others = [x for x in res.rejections if x.rule.goal == rej.rule.goal]
        if len(others) < len(KB.rules_for(rej.rule.goal)):
            continue
        shown.add(rej.rule.goal)
        rq = KB.questions[rej.qid]
        ruled_out_items.append({
            'did': rej.rule.goal,
            'cause': KB.diagnoses[rej.rule.goal].cause,
            'qid': rej.qid,
            'expected': rq.option_text(rej.expected),
            'actual': rq.option_text(rej.actual),
        })

    qa_log = [
        {
            'rule_code': f.qid,
            'question_text': KB.questions[f.qid].text,
            'answer': f.answer,
            'answer_label': KB.questions[f.qid].option_text(f.answer),
            'next_rule_code': KB.questions[f.qid].next_node(f.answer),
            'is_preset': f.qid in preset,
        }
        for f in res.facts
    ]

    return {
        'done': True,
        'status': res.status,
        'structured': structured,
        'how_text': EXPLAINER.how(res),
        'ruled_out_text': EXPLAINER.ruled_out(res),
        'ruled_out_items': ruled_out_items,
        'qa_log': qa_log,
        'rejected_hypothesis': rejected_hypothesis,
    }
