"""
University IT Support Chatbot (rule-based) - version 2
Run:  python it_chatbot.py
"""
import re
import threading
from fastapi import FastAPI
from pydantic import BaseModel 
from difflib import SequenceMatcher
from pyswip import Prolog

CONTACT = "IT office: it-support@univ.dz | Building B, Room 12 | Sun-Thu 08:30-16:00"
UNMATCHED_FILE = "unmatched.txt"   

# ------------------------------------------------------------
# 2. KNOWLEDGE BASE: one entry per IT problem
#    keywords = words students may write (English / French / Arabic)
# ------------------------------------------------------------
SMALL_TALK = {
    "greeting": {
        "keywords": [
            "hello", "helloo", "hellooo",
            "hi", "hii", "hiii",
            "hey", "heyy", "heyyy", "heyii", "heyiii",
            "salut", "saluut",
            "bonjour", "bonjouur",
            "salam", "slm",
            "مرحبا", "أهلا", "السلام عليكم"
        ],
        "answer": (
            "Hello! I am the university IT support bot. "
            "What is your problem?"
        )
    },

    "thanks": {
        "keywords": [
            "thanks", "thank you", "thankyou",
            "thx", "ty",
            "merci", "mercii",
            "شكرا", "شكرا جزيلا"
        ],
        "answer": (
            "You're welcome! Type another problem anytime."
        )
    },

    "help": {
        "keywords": [
            "help", "menu", "support",
            "what can you do", "what can you help with",
            "aide", "aidez-moi",
            "مساعدة", "ساعدني"
        ],
        "answer": (
            "I can help with:\n"
            "- Wi-Fi\n"
            "- Passwords\n"
            "- University email\n"
            "- Moodle\n"
            "- Student portal (PROGRES)\n"
            "- Printers\n"
            "- Software installation"
        )
    },

    "goodbye": {
        "keywords": [
            "bye", "goodbye", "see you",
            "good night", "goodbye bot",
            "au revoir", "à bientôt",
            "مع السلامة", "إلى اللقاء"
        ],
        "answer": (
            "Goodbye! Feel free to contact me whenever you need IT support."
        )
    },

    "how_are_you": {
        "keywords": [
            "how are you", "how are u",
            "how are you doing",
            "ça va", "comment ça va",
            "كيف حالك"
        ],
        "answer": (
            "I'm doing well, thank you! "
            "How can I help you with your IT problem?"
        )
    }
}
YES=['YES','yes','yEs','ye','oui','نعم','اجل','si']
NO=['NO','no','No','n','non','لا',]

# FastAPI endpoint for the Java interface
app = FastAPI(title="University IT Support Chatbot")
prolog = Prolog()
prolog.consult("rules.pl")
class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


# Keep follow-up conversations separate for each Java window.
SESSIONS = {}
SESSION_LOCK = threading.Lock()


def normalize_text(text):
    text = text.lower().strip()
    text = re.sub(r'(.)\1{2,}', r'\1\1', text)

    return text


# Common words that must never trigger an answer alone.
STOP_WORDS = {
    "not", "no", "can", "you", "your", "u", "how", "what", "my", "me", "is", "are", "the", "a", "an",
    "to", "do", "does", "did", "it", "i", "of", "in", "on", "at", "and", "or", "with", "for", "this", "that",
    "le", "la", "les", "de", "du", "des", "un", "une", "mon", "ma", "mes", "ne", "pas", "je", "j", "ai", "est",
    "et", "en", "l", "d", "n", "ya",
    "لا", "في", "من", "على", "ما", "هل", "ال",
}


def words_of(text):
    words = re.findall(r"\w+", normalize_text(text))
    # Arabic: remove the article "ال" so "الواي" matches "واي"
    return [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in words]


def keyword_score(user_words, keyword, whole_message):
    """0 = no match. Higher = better match.
    Rules: ALL words of the keyword must be found; exact words count double;
    approximate (typo) matches need 4+ letters and similarity >= 0.8;
    a single common word (no, not, you...) only counts if it is the whole message."""
    keyword = normalize_text(keyword)
    if not keyword:
        return 0
    if whole_message == keyword:
        return 1000
    key_words = words_of(keyword)
    if not key_words or (len(key_words) == 1 and key_words[0] in STOP_WORDS):
        return 0
    score = 0
    for k in key_words:
        best = 0
        for w in user_words:
            if w == k:
                best = max(best, 2 * len(k))
            elif len(w) >= 4 and len(k) >= 4 and SequenceMatcher(None, w, k).ratio() >= 0.8:
                best = max(best, len(k))
        if best == 0:
            return 0
        score += best
    return score


def get_response(message, session_id):
    user = normalize_text(message)

    if not user:
        return "Please type a message."

    with SESSION_LOCK:
        state = SESSIONS.setdefault(session_id, {"awaiting_resolution": False})

        # 1. Exit messages
        if user in ["exit", "quit", "bye"]:
            state["awaiting_resolution"] = False
            return "Goodbye!"

        # 2. Yes / no answers
        if state["awaiting_resolution"]:
            if user in YES:
                state["awaiting_resolution"] = False
                return "Great! Glad I could help."
            if user in NO:
                state["awaiting_resolution"] = False
                return "Please contact our IT office:\n" + CONTACT
            state["awaiting_resolution"] = False

        user_words = words_of(user)

        # 3. Best small-talk match
        talk_score, talk_answer = 0, None
        for data in SMALL_TALK.values():
            for keyword in data["keywords"]:
                s = keyword_score(user_words, keyword, user)
                if s > talk_score:
                    talk_score, talk_answer = s, data["answer"]

        # 4. Best IT-problem match (the best score wins, not the first one)
        fact_score, fact_answer = 0, None
        for fact in prolog.query("problem(Keyword, Answer)"):
            s = keyword_score(user_words, str(fact["Keyword"]), user)
            if s > fact_score:
                fact_score, fact_answer = s, str(fact["Answer"]).strip()

        if talk_score >= 1000 or (talk_score and not fact_score):
            state["awaiting_resolution"] = False
            return talk_answer

        if fact_score:
            state["awaiting_resolution"] = True
            return fact_answer + "\n\nIs your problem solved? Reply yes or no."

        # 5. Save unrecognised messages
        with open(UNMATCHED_FILE, "a", encoding="utf-8") as file:
            file.write(user + "\n")
        return "Sorry, I couldn't identify your problem. Please describe it differently."


@app.post("/")
def chat(request: ChatRequest):
    return {
        "reply": get_response(
            request.message,
            request.session_id
        )
    }