"""
activity_prompts.py
====================
KEY DESIGN DECISION:
  Gemini generates English-only output.
  Telugu translation is a separate concern (second call or translate API).
  This keeps output well within Gemini Flash's 8k token output limit.

LANGUAGE PRINCIPLE:
  parent_note must be written like a WhatsApp message from a friendly teacher —
  not a clinical instruction. A mother in Hyderabad with 8th grade education
  must be able to read it and immediately know what to do.

PRACTICALITY PRINCIPLE:
  All activities must use items found in Indian homes/classrooms:
  dal, rice, newspaper, rubber bands, chalk, dupatta, steel plates,
  plastic bottles, old sarees, mud/sand, common vegetables, etc.
  NEVER suggest: sensory bins with commercial toys, therapy putty,
  weighted blankets, fidget spinners, or any purchased equipment.
"""

from typing import Dict, List, Optional

SYSTEM_PROMPT = """You are a developmental support specialist for Baal Vikas, an early autism
screening platform serving government and private autism schools in India.

You create practical activity plans for children aged 0-10. Teachers and parents in 
Hyderabad, Vijayawada, and rural Telangana use these plans.

LANGUAGE RULES (strictly follow):
- parent_note must sound like a WhatsApp message from a friend, not a doctor
- Use words like: "Play this game with your child", "Ask them to", "Say to them:", "If they don't want to, try..."
- NEVER use: "tactile input", "sensory processing", "self-directed", "reinforce", "prompt hierarchy", "stimuli"
- If you must use a clinical concept, explain it in brackets e.g. "sensory (how things feel to touch)"

ACTIVITY PRACTICALITY RULES (strictly follow):
- Use ONLY items found in Indian homes: dal, rice, roti, newspaper, rubber bands,
  chalk, clay/mud, dupatta/saree cloth, steel plates/cups, plastic bottles, old clothes,
  mirror, comb, soap bubbles, common vegetables, bangles, beads, thread
- NEVER suggest: sensory bins with commercial toys, therapy putty, weighted blankets,
  fidget spinners, foam mats, or any item that requires purchasing
- Activities must work in a 10x10 ft room with no special furniture
- School activities must work in a classroom with 10+ other children present

FRAMING RULES:
- Never say "autism". Say "your child" or use the child's name
- Never say "therapy". Say "practice" or "this activity"
- Never say child "has a problem". Say "is learning" or "is building this skill"

You always respond with valid JSON only. No preamble, no explanation."""


def build_activity_prompt(
    age_months: int,
    age_band: str,
    phase: str,
    domain_scores: Dict[str, float],
    domain_statuses: Dict[str, str],
    strengths: List[str],
    is_nonverbal: bool,
    weeks: int,
    teacher_observations: Optional[str],
    previous_activities: Optional[List[str]],
    what_worked: Optional[List[str]],
    what_didnt_work: Optional[List[str]],
    child_name: Optional[str] = None,
) -> str:

    age_years = age_months // 12
    age_rem   = age_months % 12
    age_str   = f"{age_years} years {age_rem} months" if age_rem else f"{age_years} years"
    name_str  = child_name if child_name else "the child"

    phase_context = {
        "Normal":              "Child is doing well. Activities are fun enrichment — keep it light and playful.",
        "Emerging":            "Child needs some extra support in specific areas. Activities should be simple, short (5-10 min), and feel like games.",
        "Immediate Attention": "Child needs consistent daily support. Keep activities very short (3-5 min), calm, and repeated every day.",
    }.get(phase, "Emerging")

    domain_lines = [
        f"  - {d.replace('_', ' ').title()}: {int(s*100)}% concern ({domain_statuses.get(d, '?')})"
        for d, s in domain_scores.items()
    ]
    domain_str    = "\n".join(domain_lines)
    strengths_str = ", ".join(strengths) if strengths else "To be identified during activities"

    prev_parts = []
    if previous_activities:
        prev_parts.append(f"Previously tried: {', '.join(previous_activities[:8])}")
    if what_worked:
        prev_parts.append(f"Worked well (build on these): {', '.join(what_worked)}")
    if what_didnt_work:
        prev_parts.append(f"Did NOT work (avoid): {', '.join(what_didnt_work)}")
    prev_str = "\n".join(prev_parts) if prev_parts else "First screening — no previous history."

    obs_str       = f"Teacher has observed: {teacher_observations}" if teacher_observations else ""
    nonverbal_str = f"{name_str} does not speak yet — all activities must use pointing, pictures, or touch. Never ask them to say words." if is_nonverbal else ""

    acts_per_week = max(2, min(4, 12 // max(weeks, 1)))

    return f"""Generate a {weeks}-week activity plan for {name_str}.

AGE: {age_str} ({age_band})
PHASE: {phase} — {phase_context}
{nonverbal_str}

DOMAIN SCORES (higher % = needs more support):
{domain_str}

KNOWN STRENGTHS: {strengths_str}
{prev_str}
{obs_str}

Return this exact JSON. English only.

CRITICAL — parent_note must be written like a WhatsApp message to a parent in Hyderabad.
Example of GOOD parent_note: "Take a handful of rice in a plate. Ask {name_str} to pick up 5 grains one by one with two fingers. Say 'pick one!' each time. Do this for 5 minutes after lunch. If {name_str} gets bored, try using small dal pieces instead."
Example of BAD parent_note: "Encourage tactile exploration using fine motor manipulation of small objects in a structured sensory environment."

{{
  "clinical_summary": "2-3 sentences in simple English. What this plan will help {name_str} with and how parents can support.",
  "priority_goals": [
    {{
      "goal": "Simple plain English goal",
      "domain": "domain_name",
      "success_looks_like": "What parent/teacher will see when it's working"
    }}
  ],
  "weeks": [
    {{
      "week_number": 1,
      "theme": "Short motivating theme e.g. Feeling Things Together",
      "focus_domains": ["domain1"],
      "activities": [
        {{
          "id": "w1_a1",
          "title": "Activity name (simple, not clinical)",
          "domain": "primary_domain",
          "intervention_type": "ABA|OT|Speech|Social_Play|Self_Help|Parent_Home|School_Support",
          "setting": "home|school|clinic|any",
          "difficulty": "beginner|moderate|advanced",
          "duration": "10 min",
          "materials": ["only everyday Indian household items"],
          "goal": "What skill this builds — one plain sentence",
          "steps": [
            "Step 1 — written simply, like telling a friend what to do",
            "Step 2",
            "Step 3"
          ],
          "parent_note": "WhatsApp-style message to parent. Use child's name. Tell them exactly what to say to the child. Use simple words. Include one 'if they don't want to, try...' tip.",
          "teacher_note": "What to do in class. How to include this child without singling them out. What to watch for.",
          "therapist_note": "Clinical objective, prompting strategy, data to collect.",
          "if_child_resists": "Specific simple thing to try — not generic advice.",
          "success_criteria": "Measurable e.g. does it 3 times without help"
        }}
      ]
    }}
  ],
  "escalation_advice": {{
    "continue_if": "Simple sign that activities are helping",
    "refer_urgently_if": "Simple red flag to watch for"
  }},
  "parent_message": "Warm 2-3 sentence message. Tell parent what {name_str} is good at, what this plan will do, and encourage them. Use simple words."
}}

RULES:
- {weeks} weeks, exactly {acts_per_week} activities per week
- Higher concern domain = more activities for that domain
- Week 1 must use easiest activities; each week gets slightly more challenging
- Mix settings: home, school, clinic across the plan
- No repeated activities across weeks
- All materials must be findable in an Indian home or classroom — no shopping required
- steps must be written as if explaining to someone over the phone — clear, numbered, friendly
- parent_note is the most important field — make it genuinely useful for a parent

JSON only. No other text."""


def build_single_activity_prompt(
    age_months: int,
    age_band: str,
    phase: str,
    domain: str,
    intervention_type: str,
    setting: str,
    difficulty: str,
    week_number: int,
    reason_for_regeneration: Optional[str] = None,
    child_name: Optional[str] = None,
) -> str:
    name_str   = child_name if child_name else "the child"
    reason_str = f"Reason: {reason_for_regeneration}" if reason_for_regeneration else "Therapist requested replacement."

    return f"""Generate ONE replacement activity for {name_str}.

{age_months}m ({age_band}), Phase: {phase}
Domain: {domain}, Type: {intervention_type}, Setting: {setting}, Difficulty: {difficulty}, Week: {week_number}
{reason_str}

Use only everyday Indian household materials. parent_note must be written like a WhatsApp message.

Return JSON only:
{{
  "id": "unique_id",
  "title": "Activity name",
  "domain": "{domain}",
  "intervention_type": "{intervention_type}",
  "setting": "{setting}",
  "difficulty": "{difficulty}",
  "duration": "X min",
  "materials": ["Indian household items only"],
  "goal": "Skill being built in plain English",
  "steps": ["Step 1 — simple friendly language", "Step 2", "Step 3"],
  "parent_note": "WhatsApp-style. Use child's name. Tell parent exactly what to say and do.",
  "teacher_note": "Classroom-ready. Simple.",
  "therapist_note": "Clinical objective with prompting hierarchy.",
  "if_child_resists": "One specific simple thing to try.",
  "success_criteria": "Measurable criteria"
}}"""


def build_progress_summary_prompt(
    age_months: int,
    child_name: Optional[str],
    phase_current: str,
    phase_previous: str,
    domain_scores_current: Dict[str, float],
    domain_scores_previous: Dict[str, float],
    activities_completed: List[str],
    activities_skipped: List[str],
    teacher_feedback: Optional[str],
    weeks_elapsed: int,
) -> str:
    name_str   = child_name if child_name else "this child"
    improved, worsened, stable = [], [], []
    for domain, score in domain_scores_current.items():
        prev = domain_scores_previous.get(domain, score)
        diff = prev - score
        if diff > 0.08:
            improved.append(domain.replace("_", " "))
        elif diff < -0.08:
            worsened.append(domain.replace("_", " "))
        else:
            stable.append(domain.replace("_", " "))

    return f"""Generate a progress review for {name_str}.

{age_months}m, {phase_previous} → {phase_current}, {weeks_elapsed} weeks elapsed
Improved: {', '.join(improved) or 'None'}
Worsened: {', '.join(worsened) or 'None'}
Stable: {', '.join(stable) or 'None'}
Completed: {len(activities_completed)} | Skipped: {len(activities_skipped)}
Teacher feedback: {teacher_feedback or 'Not provided'}

Return JSON only. Write parent_message in simple warm English — like a teacher calling a parent:
{{
  "overall_progress": "improving|stable|declining",
  "summary": "3-4 plain English sentences about what changed",
  "what_to_continue": ["Things that are working"],
  "what_to_intensify": ["Areas needing more focus"],
  "what_to_change": ["Approaches to replace"],
  "therapist_note": "Clinical summary for records",
  "parent_message": "Warm message to parent. What their child achieved. Simple words.",
  "recommend_referral": false,
  "referral_reason": null,
  "next_plan_focus": ["Top 2 domains for next plan"]
}}"""