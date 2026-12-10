import os, re, time
import requests
import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from langchain_core.messages import SystemMessage
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.checkpoint.memory import MemorySaver

STORE_URL = os.environ.get("STORE_URL", "https://mooneye.in")
CURRENCY = os.environ.get("CURRENCY", "₹")
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
REFRESH_SECONDS = 6 * 3600          # reload products every 6 hours

# ---------------- Products ----------------
def load_products(store_url):
    rows, page = [], 1
    while True:
        r = requests.get(f"{store_url}/products.json", params={"limit": 250, "page": page}, timeout=30)
        r.raise_for_status()
        items = r.json().get("products", [])
        if not items:
            break
        for p in items:
            v = p["variants"][0] if p["variants"] else {}
            rows.append({
                "title": p["title"],
                "type": p.get("product_type", ""),
                "tags": ", ".join(p["tags"]) if isinstance(p.get("tags"), list) else p.get("tags", ""),
                "price": float(v.get("price") or 0),
                "in_stock": any(x.get("available") for x in p["variants"]),
                "description": re.sub("<[^>]+>", " ", p.get("body_html") or "")[:300],
                "url": f"{store_url}/products/{p['handle']}",
            })
        page += 1
    return pd.DataFrame(rows)

_cache = {"df": None, "at": 0}
def get_products():
    if _cache["df"] is None or time.time() - _cache["at"] > REFRESH_SECONDS:
        try:
            _cache["df"], _cache["at"] = load_products(STORE_URL), time.time()
        except Exception as e:
            print("Product refresh failed:", e)
            if _cache["df"] is None:
                raise
    return _cache["df"]

# ---------------- Search ----------------
STOP = {"show", "the", "and", "for", "with", "under", "below", "want", "any", "some", "please", "need",
        "looking", "buy", "what", "have", "you", "your", "which", "best", "price", "less", "than",
        "inr", "usd", "hii", "hello", "can", "get", "from", "that", "this", "are", "there", "give"}

def find_budget(text):
    m = re.search(r"(?:under|below|less than|upto|up to|within|max)\s*(?:rs\.?|inr|₹|\$)?\s*([\d,]+)", text.lower())
    return float(m.group(1).replace(",", "")) if m else 0

def search_products(text, top=5):
    products = get_products()
    words = [w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in STOP]
    words = [w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words]
    if not words:
        return ""
    main = (products["title"] + " " + products["type"]).str.lower()
    extra = (products["tags"] + " " + products["description"]).str.lower()
    score = sum(3 * main.str.contains(r"\b" + re.escape(w), regex=True).astype(int)
                + extra.str.contains(r"\b" + re.escape(w), regex=True).astype(int) for w in words)
    res = products.assign(score=score)
    res = res[res["score"] > 0]
    q = text.lower()
    if "ring" in q and not any(w in q for w in ["nose", "septum", "ear", "toe", "bichiya", "bichhiya"]):
        # customer asked for (finger) rings: drop nose rings, earrings and toe rings
        res = res[~res["title"].str.lower().str.contains(r"nose|septum|earring|toe[\s-]*ring|bichh?iya", regex=True)]
    budget = find_budget(text)
    if budget:
        res = res[res["price"] <= budget]
    res = res.sort_values(["score", "in_stock"], ascending=False).head(top)
    if res.empty:
        return "NO MATCHING PRODUCTS"
    return "\n".join(f"- {r.title} | {CURRENCY}{r.price:,.0f} | {'in stock' if r.in_stock else 'out of stock'} | {r.url}"
                     for r in res.itertuples())

# ---------------- LangGraph bot ----------------
class State(MessagesState):
    found: str

def retrieve(state: State):
    return {"found": search_products(state["messages"][-1].content)}

llm = ChatGroq(model=MODEL, temperature=0.3)

RULES = (f"You are a friendly sales assistant for a jewelry store. All prices are in {CURRENCY}. "
         "Reply in 2-5 short sentences of plain text (no tables, no markdown headings). "
         "Only recommend products listed under PRODUCTS FOUND that match what the customer asked for, "
         "with their exact price and full link. "
         "Never invent products, prices, discounts or policies. "
         "If PRODUCTS FOUND is empty, chat politely and ask what jewelry they are looking for. "
         "If it says NO MATCHING PRODUCTS, or none match, say you couldn't find a match and ask about style or budget. "
         "For shipping, returns or order status, ask the customer to contact support.")

def answer(state: State):
    context = SystemMessage(content=RULES + "\n\nPRODUCTS FOUND:\n" + state["found"])
    return {"messages": [llm.invoke([context] + state["messages"][-10:])]}

g = StateGraph(State)
g.add_node("retrieve", retrieve)
g.add_node("answer", answer)
g.add_edge(START, "retrieve")
g.add_edge("retrieve", "answer")
g.add_edge("answer", END)
bot = g.compile(checkpointer=MemorySaver())

# ---------------- Web API ----------------
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "https://mooneye.in,https://www.mooneye.in").split(","),
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

class ChatIn(BaseModel):
    session_id: str
    message: str

@app.get("/")
def health():
    return {"status": "ok"}

@app.post("/chat")
def chat(body: ChatIn):
    text = body.message.strip()[:500]
    if not text:
        return {"reply": "Please type a message."}
    try:
        out = bot.invoke({"messages": [("user", text)]},
                         config={"configurable": {"thread_id": body.session_id[:64]}})
        return {"reply": out["messages"][-1].content}
    except Exception as e:
        print("Chat error:", e)
        return {"reply": "Sorry, I'm having trouble right now. Please try again in a minute."}
