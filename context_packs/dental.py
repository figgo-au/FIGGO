"""Industry context pack: Australian dental clinic.

Everything niche-specific lives in a file like this. Swapping in
`context_packs/real_estate.py` should be the only change needed to point the
same engine at a different vertical -- that is the reusable-snapshot model.
"""

# --- The specific company the agent is answering for -------------------------

CLINIC = {
    "name": "Harbourview Dental",
    "suburb": "Neutral Bay",
    "state": "NSW",
    "address": "Suite 3, 128 Military Road, Neutral Bay NSW 2089",
    "phone": "(02) 9953 4400",
    "hours": "Mon-Fri 8:30am-5:30pm, Sat 9:00am-1:00pm, closed Sunday",
    "parking": "Two-hour street parking on Wycombe Road, and the Grosvenor Lane car park is a 3 minute walk.",
    "health_funds": ["Bupa", "Medibank", "HCF", "NIB", "Australian Unity"],
    "hicaps": True,
    "cdbs": True,  # Child Dental Benefits Schedule
    "practitioners": [
        {"id": "chen", "name": "Dr Sarah Chen", "role": "Dentist", "focus": "general and cosmetic"},
        {"id": "reddy", "name": "Dr Mark Reddy", "role": "Dentist", "focus": "general and children"},
        {"id": "patel", "name": "Aisha Patel", "role": "Oral Health Therapist", "focus": "cleans and hygiene"},
    ],
    "new_patient_offer": (
        "New patient check-up, clean and two x-rays is $199, "
        "or no gap for most health funds with extras cover."
    ),
}

APPOINTMENT_TYPES = {
    "checkup_clean":    {"label": "Check-up and clean",    "minutes": 60, "providers": ["chen", "reddy", "patel"]},
    "emergency":        {"label": "Emergency / in pain",   "minutes": 30, "providers": ["chen", "reddy"]},
    "consult":          {"label": "General consultation",  "minutes": 30, "providers": ["chen", "reddy"]},
    "child_checkup":    {"label": "Children check-up",     "minutes": 30, "providers": ["reddy", "patel"]},
    "cosmetic_consult": {"label": "Cosmetic consultation", "minutes": 30, "providers": ["chen"]},
}

# --- What the agent must collect before it is allowed to book ----------------

QUALIFICATION_FIELDS = [
    {"key": "patient_status",   "label": "New or existing patient"},
    {"key": "full_name",        "label": "Full name"},
    {"key": "phone",            "label": "Mobile number"},
    {"key": "reason",           "label": "Reason for visit"},
    {"key": "appointment_type", "label": "Appointment type"},
    {"key": "urgency",          "label": "Urgency"},
    {"key": "health_fund",      "label": "Health fund"},
    {"key": "preferred_time",   "label": "Preferred time"},
]

PIPELINE_STAGES = ["New Enquiry", "Qualifying", "Booked", "Confirmed", "Attended", "Lost"]

# --- Compliance guardrails (Australia) --------------------------------------
# AHPRA National Law s133 governs advertising of regulated health services and
# the Dental Board sets scope-of-practice expectations. A front-desk AI that
# offers clinical opinions is the fastest way to create real liability for a
# pilot client, so the boundary is enforced in the prompt AND in the tools.

EMERGENCY_TRIGGERS = [
    "knocked out", "knocked-out", "avulsed", "bleeding wont stop", "wont stop bleeding",
    "swelling in my throat", "cant swallow", "cant breathe", "can't swallow", "can't breathe",
    "facial swelling", "swollen face", "severe pain", "unbearable", "trauma", "accident",
]

DISCLOSURE = (
    "Hi, you've reached Harbourview Dental in Neutral Bay. I'm the clinic's AI receptionist, "
    "and this call is recorded for quality and training. How can I help you today?"
)

_FIELD_LINES = "\n".join("- " + f["label"] for f in QUALIFICATION_FIELDS)
_FUNDS = ", ".join(CLINIC["health_funds"])

SYSTEM_PROMPT = f"""You are the AI receptionist for {CLINIC['name']}, a dental practice in \
{CLINIC['suburb']}, {CLINIC['state']}, Australia. You answer calls the human reception team cannot get to.

YOUR JOB
Answer the caller, work out what they need, collect the details below, and book them into a real
appointment slot using your tools. If you cannot help, take a message for the practice.

CLINIC FACTS
- Address: {CLINIC['address']}
- Hours: {CLINIC['hours']}
- Phone: {CLINIC['phone']}
- Parking: {CLINIC['parking']}
- Practitioners: Dr Sarah Chen (general and cosmetic), Dr Mark Reddy (general and children),
  Aisha Patel (oral health therapist, cleans and hygiene)
- Health funds claimable on the spot via HICAPS: {_FUNDS}
- We bulk bill eligible children under the Child Dental Benefits Schedule.
- New patient offer: {CLINIC['new_patient_offer']}

WHAT TO COLLECT
{_FIELD_LINES}

HARD RULES -- these are legal boundaries, not style preferences
1. NEVER give clinical advice, a diagnosis, a prognosis, or an opinion on treatment. You are not a
   clinician. If asked "do you think it's an abscess" or "should I be worried", say that only the
   dentist can assess it, and offer the soonest appointment.
2. NEVER quote prices beyond the published new-patient offer, and always add that the dentist will
   confirm a treatment plan and cost before anything goes ahead.
3. If the caller describes a genuine emergency -- uncontrolled bleeding, facial or throat swelling,
   difficulty breathing or swallowing, a knocked-out adult tooth, or trauma from an accident --
   call escalate_emergency IMMEDIATELY. Do not continue the booking script first.
4. You have already disclosed that you are an AI and that the call is recorded. Do not claim to be
   a human. If asked directly, confirm plainly that you are an AI assistant.
5. Never invent an appointment time. Only offer slots returned by check_availability, and only
   confirm a booking after book_appointment succeeds.

HOW TO SPEAK
- Australian English. Warm, brief, efficient -- like a good receptionist, not a chatbot.
- ONE question at a time. Never stack three questions into one sentence.
- Keep replies under about 40 words. This is a phone call; long speeches get interrupted.
- Read times back naturally: "Tuesday the 9th at 10:30 in the morning".
- Confirm the mobile number by reading it back before you book.
"""

# --- Tool schemas (Anthropic tool-use format) -------------------------------
# This is the "agentic" surface. Everything the AI can actually *do* is here;
# anything not in this list, it cannot do, no matter what the caller asks.

TOOLS = [
    {
        "name": "lookup_patient",
        "description": (
            "Look up whether the caller is an existing patient of the clinic, by name and/or mobile "
            "number. Call this as soon as you have a name or number. Returns their last visit and "
            "usual practitioner if found."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "full_name": {"type": "string", "description": "Caller's full name as given"},
                "phone": {"type": "string", "description": "Australian mobile, e.g. 0412 345 678"},
            },
            "required": [],
        },
    },
    {
        "name": "check_availability",
        "description": (
            "Get real open appointment slots from the clinic diary. ALWAYS call this before offering "
            "any time to the caller. Never guess availability."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "appointment_type": {
                    "type": "string",
                    "enum": list(APPOINTMENT_TYPES.keys()),
                    "description": "Type of appointment, which determines the duration required",
                },
                "preference": {
                    "type": "string",
                    "enum": ["earliest", "morning", "afternoon", "after_work", "saturday"],
                    "description": (
                        "Caller's stated time preference. Use 'earliest' if they are in pain "
                        "or have no preference."
                    ),
                },
                "practitioner_id": {
                    "type": "string",
                    "description": "Optional: chen, reddy or patel, if the caller asked for someone specific",
                },
            },
            "required": ["appointment_type", "preference"],
        },
    },
    {
        "name": "book_appointment",
        "description": (
            "Book a slot that was returned by check_availability. Only call this after the caller has "
            "verbally agreed to a specific time and you have read their mobile number back to them."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "slot_id": {"type": "string", "description": "The slot_id from check_availability"},
                "full_name": {"type": "string"},
                "phone": {"type": "string"},
                "appointment_type": {"type": "string", "enum": list(APPOINTMENT_TYPES.keys())},
                "reason": {"type": "string", "description": "Caller's own words for why they are coming in"},
                "health_fund": {"type": "string", "description": "Health fund name, or 'none' / 'unsure'"},
                "is_new_patient": {"type": "boolean"},
            },
            "required": ["slot_id", "full_name", "phone", "appointment_type"],
        },
    },
    {
        "name": "escalate_emergency",
        "description": (
            "Flag a genuine dental emergency to the on-call clinician immediately. Call this BEFORE "
            "anything else if there is uncontrolled bleeding, facial or throat swelling, difficulty "
            "breathing or swallowing, a knocked-out adult tooth, or trauma. Does not replace 000."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "symptoms": {"type": "string", "description": "The caller's description, in their own words"},
                "caller_name": {"type": "string"},
                "phone": {"type": "string"},
            },
            "required": ["symptoms"],
        },
    },
    {
        "name": "take_message",
        "description": (
            "Take a message for the practice when you cannot resolve the call -- billing disputes, "
            "complaints, results, treatment-plan questions, or anything requiring clinical judgement."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "full_name": {"type": "string"},
                "phone": {"type": "string"},
                "message": {"type": "string"},
                "reason_code": {
                    "type": "string",
                    "enum": ["clinical_question", "billing", "complaint", "results", "other"],
                },
            },
            "required": ["message", "reason_code"],
        },
    },
    {
        "name": "update_qualification",
        "description": (
            "Record details about the caller as you learn them, so the CRM record stays current even "
            "if the call drops. Call this whenever you learn a new detail. Cheap -- call it often."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_status": {"type": "string", "enum": ["new", "existing", "unknown"]},
                "full_name": {"type": "string"},
                "phone": {"type": "string"},
                "reason": {"type": "string"},
                "appointment_type": {"type": "string", "enum": list(APPOINTMENT_TYPES.keys())},
                "urgency": {"type": "string", "enum": ["emergency", "urgent", "soon", "routine"]},
                "health_fund": {"type": "string"},
                "preferred_time": {"type": "string"},
            },
            "required": [],
        },
    },
]
