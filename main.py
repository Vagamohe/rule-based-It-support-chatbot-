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


def matches_keyword(user, keyword):
    user = normalize_text(user)
    keyword = normalize_text(keyword)

    if not user or not keyword:
        return False

    user_words = re.findall(r"\w+", user)
    keyword_words = re.findall(r"\w+", keyword)

    if not user_words or not keyword_words:
        return False

    for word in user_words:
        for key in keyword_words:

            if len(word) >= 2 and key.startswith(word):
                return True

            if len(word) >= 4 and SequenceMatcher(
                None, word, key
            ).ratio() >= 0.75:
                return True

    return False

def get_response(message, session_id):
    user = normalize_text(message)

    if not user:
        return "Please type a message."

    with SESSION_LOCK:
        state = SESSIONS.setdefault(
            session_id,
            {"awaiting_resolution": False}
        )

        # 1. Handle exit messages
        if user in ["exit", "quit", "bye"]:
            state["awaiting_resolution"] = False
            return "Goodbye!"

        # 2. Handle yes/no answers
        if state["awaiting_resolution"]:

            if user in YES:
                state["awaiting_resolution"] = False
                return "Great! Glad I could help."

            if user in NO:
                state["awaiting_resolution"] = False
                return "Please contact our IT office:\n" + CONTACT

            state["awaiting_resolution"] = False

        # 3. Search Python SMALL_TALK dictionary
        for category, data in SMALL_TALK.items():
            for keyword in data["keywords"]:

                if matches_keyword(user, keyword):
                    state["awaiting_resolution"] = False
                    return data["answer"]

        # 4. Search IT problems in Prolog
        for fact in prolog.query("problem(Keyword, Answer)"):

            keyword = str(fact["Keyword"])

            if matches_keyword(user, keyword):

                answer = str(fact["Answer"]).strip()

                state["awaiting_resolution"] = True

                return (
                    answer
                    + "\n\nIs your problem solved? Reply yes or no."
                )

        # 5. Save unrecognized messages
        with open(UNMATCHED_FILE, "a", encoding="utf-8") as file:
            file.write(user + "\n")

        return (
            "Sorry, I couldn't identify your problem. "
            "Please describe it differently."
        )
@app.post("/")
def chat(request: ChatRequest):
    return {
        "reply": get_response(
            request.message,
            request.session_id
        )
    }