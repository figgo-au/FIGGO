"""The words in the sample data: conversations and knowledge-base answers.

Kept apart from crm/seed.py (which decides when and how sample rows are written) so the
copy can be edited without touching the logic. Every person and number here is invented.
"""

from __future__ import annotations

# (contact name, channel, status, [(author, text)], summary, classification)
THREADS_REAL_ESTATE = [
    ("Priya Raman", "instagram_dm", "needs_human", [
        ("customer", "Hi! Is the terrace on Cameron St still available? Could I see it this weekend?"),
        ("ai", "Hi Priya! I'm Wren & Co's AI assistant. Yes, 14 Cameron St is still available. I can book you a private inspection on Saturday at 10am or 10:30am. Which suits?"),
        ("customer", "10am please"),
        ("ai", "Done, you're booked for Saturday at 10am. What's the best number for the agent to reach you on?"),
        ("customer", "0491 570 006"),
        ("ai", "Thanks Priya, saved. Sophie will meet you at the front gate. See you Saturday!"),
    ], "Relocating from Melbourne, pre-approved; booked a private inspection of 14 Cameron St for Saturday 10am.",
        "highly_probable"),
    ("Arjun Mehta", "whatsapp", "needs_human", [
        ("customer", "नमस्ते, क्या Rozelle में 3 bedroom घर बिक्री के लिए है? Budget around 1.9m"),
        ("ai", "नमस्ते अर्जुन! मैं Wren & Co का AI सहायक हूँ। Rozelle में अभी हमारे पास 3 bedroom के दो घर बिक्री के लिए हैं। क्या आप चाहेंगे कि हमारे sales agent आपको details के साथ call करें?"),
        ("customer", "Haan please, kal shaam ko call karein"),
        ("ai", "ज़रूर। मैंने आपकी जानकारी Daniel को भेज दी है, वे कल शाम आपको call करेंगे। नई listings आने पर क्या हम आपको WhatsApp पर बता सकते हैं?"),
        ("customer", "Yes"),
    ], "Buyer after a 3-bed in Rozelle up to $1.9m; wrote in Hindi. Wants a call tomorrow evening; agreed to new-listing alerts.",
        "highly_probable"),
    ("Hannah Brooks", "web_chat", "ai_active", [
        ("customer", "Do you do free appraisals? Thinking of selling my 2 bed in Rozelle next year"),
        ("ai", "We do. Appraisals are free, take about an hour, and one of our agents walks through the property with you. Would you like me to find a time?"),
    ], None, None),
    ("Sofia Rossi", "instagram_dm", "ai_active", [
        ("customer", "hey do u have any 1 bed rentals in balmain"),
        ("ai", "Hi Sofia! I'm Wren & Co's AI assistant. I can check for you. What's your weekly budget, and when would you like to move in?"),
    ], None, "needs_follow_up"),
    ("Rahul Singh", "whatsapp", "human_active", [
        ("customer", "Sat sri akal ji, Rozelle ya Lilyfield vich 3 bedroom rent te mil sakda?"),
        ("ai", "ਸਤ ਸ੍ਰੀ ਅਕਾਲ ਰਾਹੁਲ ਜੀ! ਮੈਂ Wren & Co ਦਾ AI ਸਹਾਇਕ ਹਾਂ। ਹਾਂ ਜੀ, ਸਾਡੇ ਕੋਲ Lilyfield ਵਿੱਚ ਇੱਕ 3 bedroom ਘਰ ਹੈ। ਕੀ ਤੁਸੀਂ inspection ਲਈ ਸਮਾਂ ਚਾਹੁੰਦੇ ਹੋ?"),
        ("customer", "Pets allowed? Saade kol ek dog hai"),
        ("staff", "Hi Rahul, Maggie here. The Lilyfield house allows a small dog with the landlord's approval. I'll send you the application link."),
    ], "Renter after a 3-bed in Rozelle or Lilyfield; has a dog. Maggie is handling it.", "needs_follow_up"),
]

THREADS_GENERIC = [
    ("Priya Raman", "instagram_dm", "needs_human", [
        ("customer", "Hi! Do you have anything free this Saturday?"),
        ("ai", "Hi Priya! I'm the team's AI assistant. Yes, Saturday at 10am or 11:30am are free. Which suits?"),
        ("customer", "10am please"),
        ("ai", "You're booked for Saturday at 10am. What's the best number to reach you on?"),
        ("customer", "0491 570 006"),
        ("ai", "Thanks Priya, saved. See you Saturday!"),
    ], "Booked for Saturday 10am; first visit.", "highly_probable"),
    ("Hannah Brooks", "web_chat", "ai_active", [
        ("customer", "How much do you charge?"),
        ("ai", "Prices depend on what you need, so I'll get the team to confirm for you. What are you looking to book?"),
    ], None, None),
    ("Arjun Mehta", "whatsapp", "needs_human", [
        ("customer", "नमस्ते, क्या आप कल शाम खुले हैं?"),
        ("ai", "नमस्ते अर्जुन! मैं टीम का AI सहायक हूँ। कल हम शाम 5 बजे तक खुले हैं। क्या मैं आपके लिए समय बुक करूँ?"),
        ("customer", "Please call me"),
    ], "Asked about opening hours in Hindi; wants a call back.", "needs_follow_up"),
]

KNOWLEDGE_REAL_ESTATE = [
    ("Private inspections", "Private inspections take 30 minutes and can be booked Monday to Saturday. An agent meets you at the property."),
    ("Appraisals", "Appraisals are free. An agent visits, walks through the property with you and follows up with a written appraisal within two business days."),
    ("Renting with pets", "Pets are considered case by case with the landlord's approval. Mention your pet when you apply."),
    ("Rental applications", "Apply online after inspecting. You'll need photo ID, proof of income and two references."),
    ("Where we are", "Our office is on Darling Street, Balmain. Two-hour street parking nearby; the 433 bus stops outside."),
]

KNOWLEDGE_GENERIC = [
    ("Where we are", "We're on the main street, with street parking nearby."),
    ("Bookings", "Bookings can be made online, by message or by phone. Please give 24 hours' notice to reschedule."),
]

# (contact name, after_hours, minutes, [(who, text)], summary, classification)
CALLS = [
    ("Tom Fitzgerald", True, 3, [
        ("ai", "Hi, thanks for calling Wren and Co Property. I'm their AI assistant. How can I help you today?"),
        ("caller", "Hi, I saw 14 Cameron Street online. Is it still available? I'd love to have a look."),
        ("ai", "It is. I can book you a private inspection. Would Thursday at 2:30pm or Friday at 3:30pm suit?"),
        ("caller", "Thursday works. It's Tom Fitzgerald."),
        ("ai", "Thanks Tom. And the best number to reach you on, is it the one you're calling from?"),
        ("caller", "Yep, that's the one."),
        ("ai", "Lovely. You're booked for Thursday at 2:30. Sophie will meet you there. Anything else?"),
    ], "Called after hours about 14 Cameron St; booked a private inspection Thursday 2:30pm. Pre-approved buyer.", "highly_probable"),
    ("Grace Whitfield", False, 1, [
        ("ai", "Hi, thanks for calling Wren and Co Property. I'm their AI assistant. How can I help you today?"),
        ("caller", "Do you have anything in Bondi or Coogee?"),
        ("ai", "We look after the Inner West, mostly Balmain, Rozelle and around. For Bondi you'd want an eastern suburbs agency. Is there anything near us I can help with?"),
        ("caller", "No, that's fine, thanks."),
    ], "Looking in Bondi and Coogee, outside the agency's area.", "rejected"),
]
