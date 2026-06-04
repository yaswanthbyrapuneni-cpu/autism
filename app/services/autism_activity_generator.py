"""
autism_activity_generator.py
=============================
Activity Plan Generator for Early Autism Screening.

Takes risk engine output (domain scores + risk tier) + child age in months,
and generates a structured 2-4 week activity plan with:
  - 20+ age-appropriate activities selected per domain score
  - Activities written for teachers AND caregivers
  - All materials are everyday classroom / home items
  - Plan duration: HIGH = 4 weeks, MEDIUM = 3 weeks, LOW = 2 weeks
  - Weekly followup schedule with check-in tasks
  - Saves to autism_activity_plans table

Age bands:
  infant    :  0â€“23  months
  toddler   : 24â€“47  months  (2â€“3 years)
  preschool : 48â€“83  months  (4â€“6 years)
  school    : 84â€“119 months  (7â€“9 years)

Usage:
    generator = AutismActivityGenerator()
    plan      = generator.generate(session_id, risk_result, age_months)
    saved_id  = await generator.save(session_id, plan)
"""

import json
from datetime import date, timedelta
from typing import Dict, List, Optional
from loguru import logger

from app.services.supabase import SupabaseService


# ---------------------------------------------------------------------------
# Plan duration by risk tier
# ---------------------------------------------------------------------------
# Plan duration by overall growth direction
PLAN_WEEKS = {
    "Needs Attention": 4,  # More support needed — longer plan
    "Stable":          3,  # Maintaining — standard plan
    "Progressing":     2,  # Doing well — lighter plan, keep momentum
}

# Domain score threshold â€” domains above this get activities in the plan
DOMAIN_INCLUDE_THRESHOLD = 0.25

# How many activities to assign per domain per week
ACTIVITIES_PER_WEEK = 2


# ---------------------------------------------------------------------------
# Age band helper
# ---------------------------------------------------------------------------
def _age_band(age_months: int) -> str:
    if age_months < 24:
        return "infant"
    elif age_months < 48:
        return "toddler"
    elif age_months < 84:
        return "preschool"
    else:
        return "school"


# ===========================================================================
# ACTIVITY LIBRARY
# Organised by: domain â†’ age_band â†’ list of activity dicts
#
# Each activity has:
#   id        : unique string
#   title     : short name shown on screen
#   goal      : the skill being built (shown to teacher/caregiver)
#   steps     : clear numbered instructions anyone can follow
#   duration  : "5 min" / "10 min" etc.
#   materials : everyday classroom or home items only
#   tip       : one practical tip for the teacher/caregiver
# ===========================================================================
ACTIVITY_LIBRARY: Dict[str, Dict[str, List[Dict]]] = {

    # =========================================================
    # DOMAIN: SOCIAL COMMUNICATION
    # =========================================================
    "social_communication": {

        "infant": [
            {
                "id": "sc_inf_1",
                "title": "Name Song Game",
                "goal": "Build response to own name",
                "steps": [
                    "Sit facing the child at eye level.",
                    "Sing a simple tune and replace one word with the child's name.",
                    "Pause and wait 3â€“4 seconds after saying their name.",
                    "If the child looks at you, smile and clap gently.",
                    "Repeat 5 times in the session.",
                ],
                "duration": "5 min",
                "materials": ["No materials needed"],
                "tip": "Call from slightly to the side so the child must turn toward you.",
            },
            {
                "id": "sc_inf_2",
                "title": "Peek-a-Boo",
                "goal": "Encourage eye contact and shared excitement",
                "steps": [
                    "Cover your face with your hands.",
                    "Slowly lower your hands and say 'Peek-a-boo!' with a big smile.",
                    "Hold eye contact for 2 seconds.",
                    "Wait for the child's reaction before repeating.",
                ],
                "duration": "5 min",
                "materials": ["No materials needed"],
                "tip": "Let the child pull your hands down â€” this builds joint action.",
            },
            {
                "id": "sc_inf_3",
                "title": "Point and Look",
                "goal": "Introduce joint attention",
                "steps": [
                    "Hold a colourful object at arm's length.",
                    "Point to it clearly and say 'Look at this!'",
                    "Wait 3 seconds for the child to shift their gaze to the object.",
                    "When they look, name it and show excitement.",
                    "Repeat with 2â€“3 different objects.",
                ],
                "duration": "5 min",
                "materials": ["2â€“3 colourful toys"],
                "tip": "Keep your pointing finger still â€” don't move it around.",
            },
            {
                "id": "sc_inf_4",
                "title": "Mirror Faces",
                "goal": "Build facial imitation and social engagement",
                "steps": [
                    "Sit face to face with the child.",
                    "Make a big smile and wait 3 seconds.",
                    "Make a surprised face (wide eyes, open mouth) and wait.",
                    "If the child copies any expression, mirror it back.",
                ],
                "duration": "5 min",
                "materials": ["No materials needed"],
                "tip": "Exaggerate your expressions â€” the bigger the better for infants.",
            },
        ],

        "toddler": [
            {
                "id": "sc_tod_1",
                "title": "Call-and-Find Game",
                "goal": "Strengthen response to name",
                "steps": [
                    "Let the child move freely in the room.",
                    "Call their name once clearly from across the room.",
                    "Wait 4 seconds without repeating.",
                    "If they look or come toward you, give warm praise.",
                    "Do 5 rounds, then swap â€” child calls your name.",
                ],
                "duration": "10 min",
                "materials": ["No materials needed"],
                "tip": "Do not repeat the name if they don't respond â€” wait the full 4 seconds.",
            },
            {
                "id": "sc_tod_2",
                "title": "Show Me Your Toy",
                "goal": "Build declarative pointing and showing",
                "steps": [
                    "Place 3 toys on the floor between you.",
                    "Pick one up, hold it toward the child and say 'Look!'",
                    "Put it down and wait. See if they pick one up to show you.",
                    "If they show you anything, react with enthusiasm.",
                    "Repeat 4â€“5 times.",
                ],
                "duration": "10 min",
                "materials": ["3 familiar toys"],
                "tip": "React more to their showing than to the toy itself.",
            },
            {
                "id": "sc_tod_3",
                "title": "Follow My Point",
                "goal": "Build joint attention â€” following a point",
                "steps": [
                    "Sit beside the child.",
                    "Point to something interesting across the room â€” a picture, window, object.",
                    "Say 'Oh look!' and wait 3 seconds for them to look.",
                    "Do not touch or move toward the target.",
                    "Repeat 3 times with different targets.",
                ],
                "duration": "5 min",
                "materials": ["No materials needed"],
                "tip": "Look at the target yourself â€” children follow your gaze more than your finger.",
            },
            {
                "id": "sc_tod_4",
                "title": "Clap Together",
                "goal": "Build imitation and shared rhythm",
                "steps": [
                    "Sit face to face.",
                    "Clap your hands twice slowly and pause.",
                    "Wait for the child to clap.",
                    "If they clap, copy their rhythm back.",
                    "Build up to 3-clap and wave patterns.",
                ],
                "duration": "5 min",
                "materials": ["No materials needed"],
                "tip": "Copy whatever the child does â€” even if it is not quite the right action.",
            },
        ],

        "preschool": [
            {
                "id": "sc_pre_1",
                "title": "My Turn Your Turn Ball",
                "goal": "Build turn-taking and social engagement",
                "steps": [
                    "Sit on the floor facing the child with a ball.",
                    "Say 'My turn' and roll the ball to them.",
                    "Wait. Say nothing â€” let them work out what to do.",
                    "When they roll it back, say 'Your turn â€” good!'",
                    "Do 6â€“8 turns. Gradually add names of the activity: 'Roll it back!'",
                ],
                "duration": "10 min",
                "materials": ["One ball (any size)"],
                "tip": "Pause longer than feels comfortable â€” silence is part of turn-taking.",
            },
            {
                "id": "sc_pre_2",
                "title": "What's in the Bag?",
                "goal": "Build sharing attention and requesting",
                "steps": [
                    "Put 4â€“5 small familiar objects in a bag.",
                    "Pull one out slowly with a curious face.",
                    "Hold it up and look at the child expectantly.",
                    "Wait for them to label it, point, or react.",
                    "React with shared excitement regardless of what they say.",
                ],
                "duration": "10 min",
                "materials": ["A bag", "4â€“5 small familiar objects"],
                "tip": "Slow your reveal down â€” suspense builds attention.",
            },
            {
                "id": "sc_pre_3",
                "title": "Copy Me Dance",
                "goal": "Build motor imitation and joint attention",
                "steps": [
                    "Stand facing the child.",
                    "Do a simple action: wave both arms, stomp feet, spin once.",
                    "Say 'Copy me!' and wait 3 seconds.",
                    "Praise any attempt â€” not just exact copies.",
                    "After 3 rounds, let the child lead and you copy them.",
                ],
                "duration": "10 min",
                "materials": ["No materials needed"],
                "tip": "When you copy the child's actions they often make eye contact naturally.",
            },
            {
                "id": "sc_pre_4",
                "title": "Book Look Together",
                "goal": "Build joint attention and commenting",
                "steps": [
                    "Sit side by side with a picture book.",
                    "Point to pictures and make comments: 'Oh a dog!'",
                    "Pause and wait for the child to look where you point.",
                    "Ask 'What's this?' and wait 5 seconds before answering.",
                    "Follow the child's lead â€” if they point, react enthusiastically.",
                ],
                "duration": "10 min",
                "materials": ["Any picture book"],
                "tip": "Look at the child's face more than the book â€” check if they are with you.",
            },
        ],

        "school": [
            {
                "id": "sc_sch_1",
                "title": "Conversation Ball",
                "goal": "Build back-and-forth conversation",
                "steps": [
                    "Sit in a circle with 2â€“4 children and a ball.",
                    "Roll the ball to a child and ask a simple question.",
                    "Child must answer before rolling to the next person.",
                    "Start with easy questions: 'What did you eat today?'",
                    "Gradually build to 2-turn topics: 'Tell me more about that.'",
                ],
                "duration": "15 min",
                "materials": ["One ball"],
                "tip": "Model a full answer yourself when you roll â€” set the example.",
            },
            {
                "id": "sc_sch_2",
                "title": "Emotion Detective",
                "goal": "Build recognising and naming emotions in others",
                "steps": [
                    "Show the child a picture of a face (draw simple ones).",
                    "Ask: 'How do you think this person is feeling?'",
                    "Wait for their answer. Ask 'Why do you think that?'",
                    "Accept any reasonable answer â€” explore together.",
                    "Do 4â€“5 different emotions per session.",
                ],
                "duration": "10 min",
                "materials": ["Hand-drawn face cards or magazine pictures"],
                "tip": "Include confused, surprised, and embarrassed â€” not just happy/sad.",
            },
            {
                "id": "sc_sch_3",
                "title": "Partner Drawing",
                "goal": "Build shared attention and turn-taking in creative tasks",
                "steps": [
                    "One piece of paper shared between two children.",
                    "Child A draws one thing, then passes the pencil.",
                    "Child B adds one thing â€” they must relate it to what was drawn.",
                    "Continue until both agree the picture is done.",
                    "Ask them to tell you about it together.",
                ],
                "duration": "15 min",
                "materials": ["Paper", "Pencil or crayons"],
                "tip": "Prompt: 'What could your friend add to your drawing?'",
            },
        ],
    },

    # =========================================================
    # DOMAIN: LANGUAGE / PRAGMATICS
    # =========================================================
    "language_pragmatics": {

        "infant": [
            {
                "id": "lp_inf_1",
                "title": "Talk-and-Wait",
                "goal": "Create space for early vocalisation",
                "steps": [
                    "During any routine (feeding, dressing), narrate what you're doing.",
                    "After every 2 sentences, pause and look at the child.",
                    "Wait 5 seconds â€” smile and stay quiet.",
                    "If the child makes any sound, copy it back immediately.",
                    "This teaches conversation rhythm before words exist.",
                ],
                "duration": "Throughout routines",
                "materials": ["No materials needed"],
                "tip": "Even gurgles and raspberries deserve a response â€” copy them back.",
            },
            {
                "id": "lp_inf_2",
                "title": "Sound Imitation",
                "goal": "Build vocal imitation â€” precursor to speech",
                "steps": [
                    "Sit face to face.",
                    "Make a simple sound: 'ba', 'ma', 'da'.",
                    "Wait 5 seconds for the child to attempt the sound.",
                    "If they make any sound â€” copy it, then try yours again.",
                    "Keep sessions short: 2â€“3 minutes only.",
                ],
                "duration": "2â€“3 min",
                "materials": ["No materials needed"],
                "tip": "Match the child's volume â€” loud sounds from adults can startle.",
            },
        ],

        "toddler": [
            {
                "id": "lp_tod_1",
                "title": "Choice Words",
                "goal": "Build requesting using words or pointing",
                "steps": [
                    "Hold two objects (snack, toy) one in each hand.",
                    "Offer both: 'Do you want the apple or the biscuit?'",
                    "Wait 5 seconds.",
                    "If the child points or says any word â€” give it immediately.",
                    "If no response, gently model: 'Apple. Say apple.'",
                ],
                "duration": "During snack/play",
                "materials": ["2 snacks or 2 toys"],
                "tip": "Always give what they asked for â€” never withhold after a request.",
            },
            {
                "id": "lp_tod_2",
                "title": "Name the World",
                "goal": "Build vocabulary through environment labelling",
                "steps": [
                    "Walk slowly around the classroom or room.",
                    "Point to 5â€“6 objects and name them clearly.",
                    "On the 3rd object, point and pause â€” wait for the child to say it.",
                    "If they say it (even partially), repeat the full word enthusiastically.",
                ],
                "duration": "10 min",
                "materials": ["No materials â€” use your environment"],
                "tip": "Use 1â€“2 word labels only: 'Chair.' 'Blue chair.' Not full sentences.",
            },
            {
                "id": "lp_tod_3",
                "title": "Finish My Sentence",
                "goal": "Build vocabulary and prediction",
                "steps": [
                    "During a familiar routine or book reading, pause mid-sentence.",
                    "'We brush our...' â€” wait 4 seconds.",
                    "If the child fills in the word, celebrate it.",
                    "If not, finish it yourself and move on.",
                ],
                "duration": "Throughout the day",
                "materials": ["No materials needed"],
                "tip": "Use routines the child already knows â€” they must predict, not guess.",
            },
        ],

        "preschool": [
            {
                "id": "lp_pre_1",
                "title": "What Is This?",
                "goal": "Build labelling and description",
                "steps": [
                    "Place 5 objects on the table.",
                    "Pick one up and ask: 'What is this?'",
                    "Wait 5 seconds for a response.",
                    "If correct: repeat and expand â€” 'Yes! It's a red ball!'",
                    "If incorrect or silent: label it yourself, move on.",
                    "Do all 5 objects then shuffle and repeat.",
                ],
                "duration": "10 min",
                "materials": ["5 familiar classroom objects"],
                "tip": "Never correct harshly â€” expand their answer instead of replacing it.",
            },
            {
                "id": "lp_pre_2",
                "title": "Tell Me a Story",
                "goal": "Build narrative language",
                "steps": [
                    "Show 3 pictures cut from a magazine (or hand-drawn).",
                    "Ask: 'What's happening here?'",
                    "Listen without interrupting. Note what the child says.",
                    "Ask one follow-up: 'Then what happened?'",
                    "Do not correct grammar â€” just listen and respond naturally.",
                ],
                "duration": "10 min",
                "materials": ["3 simple pictures"],
                "tip": "Aim for a 3-sentence story by week 2 â€” don't rush.",
            },
            {
                "id": "lp_pre_3",
                "title": "Barrier Game",
                "goal": "Build describing and listening for communication",
                "steps": [
                    "Put a book standing upright between you and the child.",
                    "Both have the same 4 small objects in front of you.",
                    "You describe one: 'Put the big red block on top of the small one.'",
                    "Child must do it without seeing your arrangement.",
                    "Compare â€” then swap roles.",
                ],
                "duration": "15 min",
                "materials": ["A book as divider", "4 matching objects (blocks, cups)"],
                "tip": "When they are the describer â€” resist helping, let them struggle a little.",
            },
        ],

        "school": [
            {
                "id": "lp_sch_1",
                "title": "Show and Tell",
                "goal": "Build expressive language in a social setting",
                "steps": [
                    "Child brings one item from home or chooses one from class.",
                    "Stands and tells the group: what it is, why they chose it.",
                    "Group asks 2 questions.",
                    "Child answers both.",
                ],
                "duration": "5 min per child",
                "materials": ["Any personal object"],
                "tip": "Prepare shy children with a practice round privately beforehand.",
            },
            {
                "id": "lp_sch_2",
                "title": "Question Dice",
                "goal": "Build spontaneous and responsive conversation",
                "steps": [
                    "Write a question on each face of a cube (use stickers): "
                    "Who? What? Where? When? Why? How?",
                    "Child rolls dice and must ask someone a question using that word.",
                    "The other person answers in a full sentence.",
                    "Rotate â€” everyone takes a turn as asker and answerer.",
                ],
                "duration": "15 min",
                "materials": ["A cube/box", "Sticker labels"],
                "tip": "Model first â€” show them how 'Why?' questions work before they try.",
            },
        ],
    },

    # =========================================================
    # DOMAIN: RRB (Repetitive / Restricted Behaviors)
    # =========================================================
    "rrb": {

        "infant": [
            {
                "id": "rrb_inf_1",
                "title": "New Toy Rotation",
                "goal": "Gently expand play with variety",
                "steps": [
                    "Each session, introduce one new object alongside a favourite.",
                    "Place both in front of the child.",
                    "Do not take away the favourite â€” just add the new one.",
                    "If the child explores the new one even briefly, react positively.",
                    "Over 2 weeks, introduce 8â€“10 different textures/shapes.",
                ],
                "duration": "10 min",
                "materials": ["Household objects: spoon, cloth, box, cup"],
                "tip": "Novelty does not need to be toys â€” a scarf or wooden spoon works perfectly.",
            },
            {
                "id": "rrb_inf_2",
                "title": "Vary the Routine",
                "goal": "Build tolerance for small changes",
                "steps": [
                    "Pick one daily routine: snack, nappy change, or arrival.",
                    "Change one tiny thing each day: different cup, sit in a different spot.",
                    "Keep everything else the same.",
                    "If the child accepts the change calmly, praise them.",
                    "If distressed, acknowledge it and revert â€” try again tomorrow.",
                ],
                "duration": "Part of daily routine",
                "materials": ["No materials needed"],
                "tip": "Start with the smallest possible change â€” even a different coloured cup.",
            },
        ],

        "toddler": [
            {
                "id": "rrb_tod_1",
                "title": "First-Then Board",
                "goal": "Build flexibility through predictable structure",
                "steps": [
                    "Make a simple two-picture board: FIRST [picture] THEN [picture].",
                    "Show the child: 'First we stack blocks, then we get a snack.'",
                    "Follow through every time.",
                    "Gradually change the FIRST activity while keeping the THEN reward.",
                ],
                "duration": "Throughout transitions",
                "materials": ["Paper", "2 drawn or printed pictures"],
                "tip": "The THEN must be something the child genuinely wants.",
            },
            {
                "id": "rrb_tod_2",
                "title": "Build It Different",
                "goal": "Introduce flexible play with blocks",
                "steps": [
                    "Build a tower together with blocks.",
                    "Next session, suggest: 'Let's make a house instead.'",
                    "If the child insists on a tower, add one block differently each time.",
                    "Praise any acceptance of variation.",
                ],
                "duration": "10 min",
                "materials": ["Building blocks or stacking cups"],
                "tip": "Never force a change â€” always suggest and observe.",
            },
        ],

        "preschool": [
            {
                "id": "rrb_pre_1",
                "title": "Play It a New Way",
                "goal": "Expand play schemas â€” use toys in different ways",
                "steps": [
                    "Take a familiar toy the child uses repetitively.",
                    "Play alongside them using the same toy differently.",
                    "Do not comment â€” just model.",
                    "After 3 sessions, gently ask: 'Can we try it your way, then my way?'",
                ],
                "duration": "10 min",
                "materials": ["Child's familiar toy"],
                "tip": "Never take the toy or stop the child â€” play alongside, not instead.",
            },
            {
                "id": "rrb_pre_2",
                "title": "Transition Timer",
                "goal": "Build tolerance for activity endings",
                "steps": [
                    "Before ending any activity, show a visual timer (draw a circle, shade it).",
                    "'When the circle is done, we will put the blocks away.'",
                    "Give 1-minute and 30-second warnings.",
                    "After a calm transition, give specific praise: 'You stopped so well!'",
                ],
                "duration": "Part of all transitions",
                "materials": ["Paper and pencil for a simple drawn timer"],
                "tip": "Be consistent â€” use the timer every time until it becomes the routine.",
            },
            {
                "id": "rrb_pre_3",
                "title": "Feelings Check-In",
                "goal": "Name feelings during unexpected changes",
                "steps": [
                    "When a change happens, crouch to child's level.",
                    "Say: 'I can see you're feeling upset. That's okay.'",
                    "Wait quietly for 20 seconds.",
                    "Then offer: 'Would you like to [familiar calming activity]?'",
                ],
                "duration": "As needed",
                "materials": ["No materials needed"],
                "tip": "Name the feeling before offering a solution â€” validation comes first.",
            },
        ],

        "school": [
            {
                "id": "rrb_sch_1",
                "title": "Interest Bridge",
                "goal": "Use the child's special interest as a bridge to new topics",
                "steps": [
                    "Identify what the child is intensely interested in.",
                    "Connect a lesson topic to that interest.",
                    "Example: loves trains â†’ use trains to teach counting, geography, history.",
                    "Gradually introduce information beyond the core interest.",
                ],
                "duration": "Integrated into lessons",
                "materials": ["No materials needed"],
                "tip": "The goal is not to reduce the interest â€” it is to extend it outward.",
            },
            {
                "id": "rrb_sch_2",
                "title": "Change-One-Thing",
                "goal": "Build tolerance for routine variation",
                "steps": [
                    "Each week, change one small part of the class routine.",
                    "Announce it clearly in advance: 'Today we do maths before reading.'",
                    "Acknowledge if the child finds it hard: 'Change can feel strange.'",
                    "After the session: 'You handled that change really well!'",
                ],
                "duration": "Whole-class activity",
                "materials": ["No materials needed"],
                "tip": "Whole-class changes normalise flexibility without singling anyone out.",
            },
        ],
    },

    # =========================================================
    # DOMAIN: SENSORY / REGULATION
    # =========================================================
    "sensory_regulation": {

        "infant": [
            {
                "id": "sr_inf_1",
                "title": "Calm Hold",
                "goal": "Build co-regulation through physical presence",
                "steps": [
                    "When the child is distressed, hold them close and stay calm.",
                    "Use a slow rocking motion â€” around 60 rocks per minute.",
                    "Breathe slowly and audibly â€” babies tune to your breath.",
                    "Do not try to distract until the child's body begins to relax.",
                ],
                "duration": "As needed",
                "materials": ["No materials needed"],
                "tip": "Your calm body is the regulation tool â€” not toys or words.",
            },
            {
                "id": "sr_inf_2",
                "title": "Texture Exploration",
                "goal": "Build sensory tolerance through gentle exposure",
                "steps": [
                    "Collect 4 surfaces with different textures: smooth cloth, rough towel, soft sponge, cool spoon.",
                    "Gently touch each to the child's hand while narrating: 'Soft... rough...'",
                    "Watch the child's reaction â€” go at their pace.",
                    "Do not persist with anything that causes clear distress.",
                ],
                "duration": "5 min",
                "materials": ["Cloth", "Towel", "Sponge", "Spoon"],
                "tip": "Start with the texture the child seems most comfortable with.",
            },
        ],

        "toddler": [
            {
                "id": "sr_tod_1",
                "title": "Bubble Breathing",
                "goal": "Teach simple self-calming through breath",
                "steps": [
                    "Blow bubbles slowly yourself first.",
                    "Say: 'Breathe in... now blow slowly to make a big bubble.'",
                    "Practise 5 times together.",
                    "Over time, fade the bubbles: 'Pretend to blow a bubble.'",
                    "Use this as the go-to calm-down signal.",
                ],
                "duration": "5 min",
                "materials": ["Bubble solution and wand (or just pretend)"],
                "tip": "Practise when calm â€” not only when the child is already upset.",
            },
            {
                "id": "sr_tod_2",
                "title": "Squish and Squeeze",
                "goal": "Provide sensory input that supports self-regulation",
                "steps": [
                    "Give the child playdough or a soft cloth to squeeze.",
                    "Show them: 'Squeeze hard... now let go slowly.'",
                    "Repeat 5 times.",
                    "Offer this during transitions or when the child seems overwhelmed.",
                ],
                "duration": "5 min",
                "materials": ["Playdough or a soft cloth"],
                "tip": "This works best as a proactive tool â€” offer before meltdowns, not during.",
            },
        ],

        "preschool": [
            {
                "id": "sr_pre_1",
                "title": "Feelings Thermometer",
                "goal": "Build emotional awareness and self-labelling",
                "steps": [
                    "Draw a thermometer on paper with 5 zones: 1=calm, 5=very upset.",
                    "Each morning, ask the child to point to how they feel.",
                    "Name it with them: 'You're at a 3 â€” a bit wobbly today.'",
                    "If high: 'What would help bring it down?' Let them suggest.",
                ],
                "duration": "2 min per day",
                "materials": ["Paper", "Pencil/crayons"],
                "tip": "Make your own thermometer too â€” show them it is normal to feel a 4 sometimes.",
            },
            {
                "id": "sr_pre_2",
                "title": "Calm Corner",
                "goal": "Give the child a predictable self-regulation space",
                "steps": [
                    "Designate a corner with a cushion and 1â€“2 calming items (soft toy, book).",
                    "Tell the child: 'When you feel upset, you can go to the calm corner.'",
                    "Never send them there as punishment.",
                    "Practise going there when calm first so they know what it feels like.",
                ],
                "duration": "Ongoing",
                "materials": ["Cushion", "1â€“2 soft items"],
                "tip": "Visit the corner yourself sometimes â€” normalise its use.",
            },
            {
                "id": "sr_pre_3",
                "title": "Slow Walk",
                "goal": "Use movement to shift from dysregulation to calm",
                "steps": [
                    "When a child is escalating, say: 'Let's take a slow walk.'",
                    "Walk very slowly around the room or corridor.",
                    "Breathe audibly and match your pace to theirs.",
                    "No problem-solving talk during the walk â€” just move.",
                    "After 2â€“3 minutes, sit together quietly.",
                ],
                "duration": "2â€“5 min",
                "materials": ["No materials needed"],
                "tip": "Movement regulates the nervous system faster than talking does.",
            },
        ],

        "school": [
            {
                "id": "sr_sch_1",
                "title": "Body Check-In",
                "goal": "Build body awareness and early distress recognition",
                "steps": [
                    "At the start of each day, lead a 2-minute body scan.",
                    "'Close your eyes. Notice your shoulders â€” are they tight?'",
                    "'Notice your stomach. Notice your hands.'",
                    "Ask: 'Is any part of your body telling you something today?'",
                ],
                "duration": "2 min",
                "materials": ["No materials needed"],
                "tip": "Do this as a whole class â€” individual children feel less exposed.",
            },
            {
                "id": "sr_sch_2",
                "title": "Worry Box",
                "goal": "Externalise worries to reduce anxiety-driven rigidity",
                "steps": [
                    "Keep a small box in the classroom.",
                    "When a child is visibly anxious, offer a slip of paper.",
                    "They write or draw their worry and put it in the box.",
                    "'The box will hold it while you do your work.'",
                    "End of day: teacher reviews privately â€” address if needed.",
                ],
                "duration": "As needed",
                "materials": ["Small box", "Paper slips", "Pencil"],
                "tip": "Never read aloud or share â€” the box must feel safe.",
            },
        ],
    },
}


# ===========================================================================
# FOLLOWUP CHECK-IN TASKS
# Short 2â€“3 task mini-screenings, one per week
# Same format as protocol tasks but briefer â€” for progress tracking
# ===========================================================================
FOLLOWUP_TASKS: Dict[str, List[Dict]] = {
    "social_communication": [
        {
            "task": "Response to name",
            "instruction": "Call the child's name 3 times with a 4-second gap. Note how many times they looked.",
            "record": "Looked: 0 / 1 / 2 / 3 times",
        },
        {
            "task": "Pointing follow",
            "instruction": "Point to 2 objects across the room. Note if child looks where you point.",
            "record": "Followed point: 0 / 1 / 2 times",
        },
    ],
    "language_pragmatics": [
        {
            "task": "Speech response",
            "instruction": "Show child a familiar object. Ask 'What is this?' Wait 5 seconds. Note response.",
            "record": "Response: None / Single word / Phrase / Sentence",
        },
    ],
    "rrb": [
        {
            "task": "Activity transition",
            "instruction": "Give child a 1-minute warning before ending a preferred activity. Note their reaction.",
            "record": "Reaction: Calm / Mild protest / Significant distress",
        },
    ],
    "sensory_regulation": [
        {
            "task": "Emotion check-in",
            "instruction": "Ask child to point to how they feel on a 1â€“5 scale at start of day.",
            "record": "Rating: 1 / 2 / 3 / 4 / 5",
        },
    ],
}


# ===========================================================================
# MAIN GENERATOR CLASS
# ===========================================================================
class AutismActivityGenerator:

    def generate(
        self,
        session_id: str,
        risk_result: Dict,
        age_months: int,
    ) -> Dict:
        """
        Generate an activity plan that is aware of previous sessions.

        Flow:
          1. Fetch previous session plan and teacher confirmations for this child
          2. Determine which activities worked (teacher did them + domain improved)
          3. Keep working activities, replace ones that didnt move the needle
          4. Always surface strength domains so teacher knows where to build from
          5. Save plan mapped to correct DB columns
        """
        try:
            domain_scores    = risk_result.get("domain_scores", {})
            domain_statuses  = risk_result.get("domain_statuses", {})
            overall_direction= risk_result.get("overall_direction", "Stable")
            strengths        = risk_result.get("strengths", [])
            is_nonverbal     = risk_result.get("is_nonverbal", False)
            band             = _age_band(age_months)
            weeks            = PLAN_WEEKS.get(overall_direction, 3)

            logger.info(
                f"[ActivityGenerator] Generating plan -- "
                f"direction={overall_direction}, age={age_months}m ({band}), weeks={weeks}"
            )

            # -- Fetch previous context for this child --
            prev_context = _fetch_previous_context(session_id)
            prev_activity_ids   = prev_context["activity_ids"]
            confirmed_ids       = prev_context["confirmed_ids"]
            prev_domain_scores  = prev_context["prev_domain_scores"]

            # -- Decide which domains need focus --
            active_domains = _select_focus_domains(
                domain_scores, domain_statuses, overall_direction
            )

            logger.info(f"[ActivityGenerator] Focus domains: {active_domains}")

            # -- Select activities with previous context awareness --
            selected_activities = _select_activities_smart(
                active_domains, band, weeks,
                prev_activity_ids, confirmed_ids,
                domain_scores, prev_domain_scores,
            )

            # -- Build weekly plan --
            weekly_plan = _build_weekly_plan(selected_activities, weeks)

            # -- Build followup schedule --
            followup_schedule = _build_followup_schedule(active_domains, weeks)

            # -- Build teacher observation notes --
            teacher_notes = _build_teacher_notes(
                domain_statuses, strengths, is_nonverbal, overall_direction
            )

            plan = {
                "session_id":          session_id,
                "overall_direction":   overall_direction,
                "age_months":          age_months,
                "age_band":            band,
                "plan_duration_weeks": weeks,
                "focus_domains":       active_domains,
                "domain_scores":       domain_scores,
                "domain_statuses":     domain_statuses,
                "strengths":           strengths,
                "is_nonverbal":        is_nonverbal,
                "weekly_plan":         weekly_plan,
                "followup_schedule":   followup_schedule,
                "teacher_notes":       teacher_notes,
                "is_followup_plan":    bool(prev_activity_ids),
                "total_activities":    sum(len(w["activities"]) for w in weekly_plan),
                "generated_date":      date.today().isoformat(),
            }

            logger.info(
                f"[ActivityGenerator] Plan ready -- "
                f"{plan['total_activities']} activities over {weeks} weeks, "
                f"followup={plan['is_followup_plan']}"
            )

            return plan

        except Exception as e:
            logger.error(f"[ActivityGenerator] Generation failed: {e}")
            return {"error": str(e), "session_id": session_id}

    async def save(self, session_id: str, plan: Dict) -> Optional[str]:
        """
        Save the generated plan to autism_activity_plans table.
        Maps plan fields to actual DB column names.
        """
        try:
            result = (
                SupabaseService.supabase
                .table("autism_activity_plans")
                .insert({
                    "session_id":       session_id,
                    "duration_weeks":   plan.get("plan_duration_weeks", 3),
                    "focus_domains":    plan.get("focus_domains", []),
                    "activities":       plan.get("weekly_plan", []),
                    "followup_schedule": plan.get("followup_schedule", []),
                    "completion_status": {},
                    "parent_notes":     plan.get("teacher_notes", ""),
                })
                .execute()
            )

            if result.data:
                plan_id = result.data[0].get("id")
                logger.info(f"[ActivityGenerator] Plan saved -- id={plan_id}")
                return plan_id

            logger.error("[ActivityGenerator] DB insert returned no data")
            return None

        except Exception as e:
            if _is_missing_relation_error(e):
                logger.warning(
                    "[ActivityGenerator] autism_activity_plans missing; "
                    f"saving fallback plan in screening_sessions for session={session_id}"
                )
                _save_plan_to_legacy_session(session_id, plan)
                return None
            logger.error(f"[ActivityGenerator] Failed to save plan: {e}")
            return None


# ===========================================================================
# HELPERS
# ===========================================================================

def _fetch_previous_context(session_id: str) -> Dict:
    """
    For the child linked to this session, fetch:
      - The previous session's activity plan (which activity IDs were assigned)
      - The teacher's followup confirmations (which IDs were actually completed)
      - The previous session's domain scores (to compute what improved)

    Returns safe empty defaults if this is session 1 or no data found.
    """
    try:
        # Get child_id from current session
        session_row = (
            SupabaseService.supabase
            .table("autism_screening_sessions")
            .select("child_id")
            .eq("id", session_id)
            .single()
            .execute()
        )
        if not session_row.data:
            return _empty_prev_context()

        child_id = session_row.data["child_id"]

        # Get the most recent PREVIOUS completed session for this child
        prev_session = (
            SupabaseService.supabase
            .table("autism_screening_sessions")
            .select("id")
            .eq("child_id", child_id)
            .eq("status", "completed")
            .neq("id", session_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )

        if not prev_session.data:
            return _empty_prev_context()

        prev_session_id = prev_session.data[0]["id"]

        # Get previous activity plan — extract activity IDs
        prev_plan = (
            SupabaseService.supabase
            .table("autism_activity_plans")
            .select("activities")
            .eq("session_id", prev_session_id)
            .single()
            .execute()
        )

        prev_activity_ids = []
        if prev_plan.data:
            weekly = prev_plan.data.get("activities", [])
            for week in weekly:
                for item in week.get("activities", []):
                    act_id = item.get("activity", {}).get("id")
                    if act_id:
                        prev_activity_ids.append(act_id)

        # Get teacher confirmations from followup checks
        followups = _fetch_confirmed_followups(prev_session_id)

        confirmed_ids = []
        if followups:
            for row in followups:
                completed = row.get("activities_completed") or []
                confirmed_ids.extend(completed)

        # Get previous domain scores for comparison
        prev_results = (
            SupabaseService.supabase
            .table("autism_model_results")
            .select("social_communication_score,language_pragmatics_score,rrb_score,sensory_regulation_score")
            .eq("session_id", prev_session_id)
            .single()
            .execute()
        )

        prev_domain_scores = {}
        if prev_results.data:
            prev_domain_scores = {
                "social_communication": float(prev_results.data.get("social_communication_score", 0)),
                "language_pragmatics":  float(prev_results.data.get("language_pragmatics_score", 0)),
                "rrb":                  float(prev_results.data.get("rrb_score", 0)),
                "sensory_regulation":   float(prev_results.data.get("sensory_regulation_score", 0)),
            }

        logger.info(
            f"[ActivityGenerator] Prev context -- "
            f"session={prev_session_id}, "
            f"prev_activities={len(prev_activity_ids)}, "
            f"confirmed={len(confirmed_ids)}"
        )

        return {
            "activity_ids":      prev_activity_ids,
            "confirmed_ids":     confirmed_ids,
            "prev_domain_scores": prev_domain_scores,
        }

    except Exception as e:
        logger.warning(f"[ActivityGenerator] Could not fetch previous context: {e}")
        return _empty_prev_context()


def _empty_prev_context() -> Dict:
    return {
        "activity_ids":      [],
        "confirmed_ids":     [],
        "prev_domain_scores": {},
    }


def _fetch_confirmed_followups(session_id: str) -> List[dict]:
    """
    Load completed followups while tolerating schema variants:
    - completed (boolean)
    - status='completed'
    - no completion column (returns all rows for session)
    """
    try:
        result = (
            SupabaseService.supabase
            .table("autism_followup_checks")
            .select("activities_completed")
            .eq("session_id", session_id)
            .eq("completed", True)
            .execute()
        )
        return result.data or []
    except Exception as completed_error:
        text = str(completed_error).lower()
        if "completed" not in text:
            raise

    try:
        result = (
            SupabaseService.supabase
            .table("autism_followup_checks")
            .select("activities_completed")
            .eq("session_id", session_id)
            .eq("status", "completed")
            .execute()
        )
        return result.data or []
    except Exception as status_error:
        text = str(status_error).lower()
        if "status" not in text:
            raise

    logger.warning(
        "[ActivityGenerator] followup completion flag missing; loading all followup rows"
    )
    result = (
        SupabaseService.supabase
        .table("autism_followup_checks")
        .select("activities_completed")
        .eq("session_id", session_id)
        .execute()
    )
    return result.data or []


def _select_focus_domains(
    domain_scores: Dict,
    domain_statuses: Dict,
    overall_direction: str,
) -> List[str]:
    """
    Decide which domains to include in the plan.

    Rules:
    - Always include domains with Needs Support / Frequent status
    - Always include at least 2 domains
    - If Progressing overall, focus on top 2 concern domains only (lighter plan)
    - If Needs Attention, include all domains above threshold
    """
    # Priority order: most concerning first
    sorted_domains = sorted(domain_scores.items(), key=lambda x: x[1], reverse=True)

    needs_support_labels = {"Needs Support", "Frequent"}

    # Domains explicitly flagged as needing support
    priority_domains = [
        d for d, _ in sorted_domains
        if domain_statuses.get(d) in needs_support_labels
    ]

    # Add developing domains if direction is not Progressing
    if overall_direction != "Progressing":
        developing_labels = {"Developing", "Occasional"}
        developing_domains = [
            d for d, _ in sorted_domains
            if domain_statuses.get(d) in developing_labels
            and d not in priority_domains
        ]
        priority_domains.extend(developing_domains)

    # Always include at least 2 domains
    if len(priority_domains) < 2:
        for d, _ in sorted_domains:
            if d not in priority_domains:
                priority_domains.append(d)
            if len(priority_domains) >= 2:
                break

    return priority_domains


def _select_activities_smart(
    active_domains: List[str],
    band: str,
    weeks: int,
    prev_activity_ids: List[str],
    confirmed_ids: List[str],
    current_scores: Dict,
    prev_scores: Dict,
) -> Dict[str, List[Dict]]:
    """
    Select activities with intelligence about what happened last time.

    Logic per domain:
    - If teacher confirmed doing activity AND domain score improved -> keep it
    - If teacher confirmed doing activity AND domain score did NOT improve -> replace it
    - If activity was assigned but NOT confirmed as done -> try it again (teacher may not have had time)
    - If first session (no prev context) -> pick fresh activities from library
    """
    selected: Dict[str, List[Dict]] = {}

    for domain in active_domains:
        domain_lib = ACTIVITY_LIBRARY.get(domain, {})
        band_acts  = domain_lib.get(band, [])

        # Fallback to closest band if none available
        if not band_acts:
            fallback_order = {
                "infant":    ["toddler", "preschool", "school"],
                "toddler":   ["infant", "preschool", "school"],
                "preschool": ["toddler", "school", "infant"],
                "school":    ["preschool", "toddler", "infant"],
            }
            for fb in fallback_order.get(band, []):
                band_acts = domain_lib.get(fb, [])
                if band_acts:
                    break

        if not band_acts:
            continue

        needed = min(ACTIVITIES_PER_WEEK * weeks, len(band_acts))

        if not prev_activity_ids:
            # First session — just pick from top of library
            selected[domain] = band_acts[:needed]
            continue

        # Domain improved since last session?
        current  = current_scores.get(domain, 0)
        previous = prev_scores.get(domain, 0)
        improved = (previous - current) > 0.05  # score went down = improvement

        keep_acts    = []
        replace_acts = []

        for act in band_acts:
            act_id = act["id"]
            was_assigned  = act_id in prev_activity_ids
            was_confirmed = act_id in confirmed_ids

            if was_assigned and was_confirmed and improved:
                # Working — keep it
                keep_acts.append(act)
            elif was_assigned and was_confirmed and not improved:
                # Teacher did it but it didnt help — replace
                replace_acts.append(act)
            elif was_assigned and not was_confirmed:
                # Was assigned but teacher didnt do it — try again
                keep_acts.append(act)
            else:
                # Fresh activity — candidate for replacement slots
                replace_acts.append(act)

        # Build final selection: keep working ones first, fill rest with fresh
        final = keep_acts[:needed]
        remaining_slots = needed - len(final)
        if remaining_slots > 0:
            fresh = [a for a in replace_acts if a not in final]
            final.extend(fresh[:remaining_slots])

        selected[domain] = final[:needed]

    return selected


def _build_weekly_plan(
    selected_activities: dict,
    weeks: int,
) -> list:
    """
    Distribute selected activities across weeks.
    Returns a list of week dicts: [{week: 1, activities: [...]}, ...]
    Each week gets ACTIVITIES_PER_WEEK activities per focus domain.
    """
    weekly_plan = []
    for week_num in range(1, weeks + 1):
        week_acts = []
        for domain, acts in selected_activities.items():
            # Rotate through activities week by week
            start = ((week_num - 1) * ACTIVITIES_PER_WEEK) % max(len(acts), 1)
            end   = start + ACTIVITIES_PER_WEEK
            slice_ = acts[start:end]
            # If we wrapped off the end, fill from beginning
            if len(slice_) < ACTIVITIES_PER_WEEK and len(acts) > 0:
                slice_ += acts[: ACTIVITIES_PER_WEEK - len(slice_)]
            for act in slice_:
                week_acts.append({**act, "domain": domain, "week": week_num})
        weekly_plan.append({"week": week_num, "activities": week_acts})
    return weekly_plan


def _build_followup_schedule(active_domains: list, weeks: int) -> list:
    """
    Build a simple weekly followup checklist the teacher fills in.
    Returns a list of check-in dicts: [{week: 1, check_items: [...]}, ...]
    """
    schedule = []
    domain_questions = {
        "social_communication": "Did the child make eye contact or respond to their name this week?",
        "language_pragmatics":  "Did the child attempt to communicate (words, gestures, sounds)?",
        "rrb":                  "Did repetitive movements seem to reduce during structured activities?",
        "sensory_regulation":   "Did the child manage transitions between activities without distress?",
    }
    for week_num in range(1, weeks + 1):
        items = [
            domain_questions[d]
            for d in active_domains
            if d in domain_questions
        ]
        items.append("Were you able to complete the assigned activities this week?")
        schedule.append({"week": week_num, "check_items": items})
    return schedule


def _build_teacher_notes(
    domain_statuses: Dict,
    strengths: List[str],
    is_nonverbal: bool,
    overall_direction: str,
) -> str:
    """
    Plain English note for the teacher — what to watch for this period.
    Written in simple language, no jargon.
    """
    notes = []

    if overall_direction == "Progressing":
        notes.append(
            "This child is making good progress. Keep doing what you are doing. "
            "The activities this week are lighter — focus on enjoying them together."
        )
    elif overall_direction == "Needs Attention":
        notes.append(
            "This child needs more consistent support this period. "
            "Try to do the activities every day, even for just 5 minutes."
        )
    else:
        notes.append(
            "This child is developing steadily. Keep the routine consistent "
            "and watch for small improvements week by week."
        )

    if strengths:
        notes.append(
            f"Build all activities starting from what the child already enjoys. "
            f"Strength areas: {', '.join(strengths)}."
        )

    if is_nonverbal:
        notes.append(
            "This child communicates without words. Use gestures, pictures, "
            "and physical activities. Never force verbal responses — "
            "any form of engagement is progress."
        )

    # Domain-specific watch-fors
    if domain_statuses.get("social_communication") == "Needs Support":
        notes.append(
            "Watch for: Does the child look at you during activities? "
            "Do they respond when you call their name? Any eye contact or pointing?"
        )
    if domain_statuses.get("rrb") == "Frequent":
        notes.append(
            "Watch for: Are the repetitive movements reducing during activities? "
            "Note what seems to trigger them and what helps the child settle."
        )
    if domain_statuses.get("sensory_regulation") == "Needs Support":
        notes.append(
            "Watch for: How does the child respond to transitions between activities? "
            "Give extra warning before changing tasks — count down out loud."
        )

    return " ".join(notes)


def _save_plan_to_legacy_session(session_id: str, plan: Dict) -> bool:
    """Persist activity-plan payload in screening_sessions.output_summary as fallback."""
    try:
        existing = (
            SupabaseService.supabase
            .table("screening_sessions")
            .select("output_summary")
            .eq("id", session_id)
            .single()
            .execute()
        )

        summary = _coerce_json_dict((existing.data or {}).get("output_summary"))
        summary["activity_plan"] = {
            "activities": plan.get("weekly_plan", []),
            "followup_schedule": plan.get("followup_schedule", []),
            "focus_domains": plan.get("focus_domains", []),
            "duration_weeks": plan.get("plan_duration_weeks", 0),
        }

        SupabaseService.supabase.table("screening_sessions").update(
            {"output_summary": json.dumps(summary, ensure_ascii=False)}
        ).eq("id", session_id).execute()
        return True
    except Exception as fallback_error:
        logger.warning(
            f"[ActivityGenerator] Legacy fallback save failed for session {session_id}: {fallback_error}"
        )
        return False


def _coerce_json_dict(raw) -> Dict:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {}
    return {}


def _is_missing_relation_error(error: Exception) -> bool:
    text = str(error).lower()
    return (
        "pgrst205" in text
        or "could not find the table" in text
        or "relation does not exist" in text
    )
