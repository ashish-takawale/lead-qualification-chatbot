# Lead Qualification Chatbot

An AI chatbot for Ashcombe & Rowe Estates, a fictional UK estate agency. It talks to buyers and sellers, checks whether the agency can help them, and collects contact details from qualified leads only.

Built with Python, LangGraph, Google Gemini, Chroma and Streamlit.

## Run it locally

You need **Python 3.11** and a **Gemini API key**, which is free from [Google AI Studio](https://aistudio.google.com/apikey).

Run these commands in the project folder. They are for Windows PowerShell; see [below](#macos-and-linux) for macOS and Linux.

**1. Install the packages**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**2. Add your key**

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace the value of `LLM_API_KEY` with your key. The same key is used for FAQ search, so the other settings can stay as they are.

**3. Start the web page**

```powershell
.venv\Scripts\python -m streamlit run app.py
```

Open http://localhost:8501 if your browser does not open by itself. Press `Ctrl+C` in the terminal to stop.

**Or chat in the command line**

```powershell
.venv\Scripts\python cli.py
```

The first company question takes a little longer, because the FAQ search index is created then. Qualified leads are saved in `leads.db`, and the log is in `bot.log`.

### Something to try

| Type this | What should happen |
|---|---|
| `I'm Sam, I want to buy a new build, nothing specific in mind` | Asks for the budget |
| `about 1.5 mil. are you open sundays?` | Answers the question, then asks for the postcode |
| `sw3 3rb` | Shows two homes, then asks for a phone number |

### macOS and Linux

Use `cp` instead of `Copy-Item`, and `.venv/bin/python` instead of `.venv\Scripts\python`.

## Tests

The tests need no key and take a few seconds:

```powershell
.venv\Scripts\python -m pytest
```

The evaluation plays 18 scripted visitors against the real Gemini and reports a pass rate. It takes about four minutes, because the free tier allows 15 requests a minute:

```powershell
.venv\Scripts\python evaluate.py
```

To save the chats as transcripts, add `--save transcripts`.

## How it works

**Gemini understands what people say. Plain Python makes the decisions.** A visitor can't talk the bot into qualifying them, because Gemini has no say in it.

```mermaid
flowchart TB
    start(["Visitor sends a message"])
    hide["HIDE CONTACT DETAILS<br/>Swap phone and email for labels"]
    understand["1. UNDERSTAND<br/>Gemini fills in a form"]
    side{"Side question?"}
    answer["2. ANSWER<br/>Gemini picks a tool:<br/>FAQ search or property lookup"]
    decide["3. DECIDE<br/>Validate, apply the rules,<br/>choose the next step"]
    reply["4. REPLY<br/>Side answer, if any,<br/>plus the next message"]

    start --> hide --> understand --> side
    side -->|"yes"| answer --> decide
    side -->|"no"| decide
    decide --> reply

    classDef ai fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef code fill:#dcfce7,stroke:#15803d,color:#111827
    class understand,answer ai
    class hide,side,decide,reply code
```

Blue steps use Gemini and green steps are plain Python. LangGraph runs the steps and remembers each conversation.

The bot keeps a form about each visitor. After every message, Python updates the form, reads the flowchart from the top and stops at the first unanswered question. So answered questions are skipped, every check still runs, and the bot returns to the right place after a side question.

More diagrams, including the architecture and the trust boundaries, are in [docs/diagrams.md](docs/diagrams.md).

| File | Its job |
|---|---|
| `bot/graph.py` | The LangGraph steps above |
| `bot/flow.py` | The flowchart, lanes A to E |
| `bot/rules.py` | Property and postcode lookups, and qualification checks |
| `bot/parsers.py` | Reads budgets, postcodes, phone numbers and emails, and hides contact details |
| `bot/llm.py` | Calls to the Gemini chat model |
| `bot/faq.py` | FAQ search with Chroma |
| `bot/messages.py` | All the fixed wording |
| `bot/leads.py` | Saves qualified leads |
| `bot/log.py` | Sets up the log |
| `app.py`, `cli.py` | The web page and the command line |

## Model

Developed and tested with **Google Gemini**: `gemini-3.5-flash-lite` for chat and `gemini-embedding-2` for FAQ search. Only Gemini is supported. The model names can be changed in `.env`.

Flash-Lite is enough because its job is small: reading short messages and wording short answers.

## Design decisions

**Each data source is searched in the way that suits it**

| Data | Method | Why |
|---|---|---|
| FAQs | RAG with Chroma | People word questions in many ways, so the search must go by meaning |
| Properties | Filtering and name search in Python | Price, postcode and availability need exact answers |
| Seller coverage | Exact match in Python | A similar postcode is a different place |

**Other choices and their trade-offs**

| Choice | Why | Trade-off |
|---|---|---|
| Fixed wording for every flowchart message | The flow is followed exactly | Less varied than AI-written replies |
| One FAQ per chunk | Each row is already short and complete | Long documents would need splitting |
| Fetch 15 FAQs for each question | When measured, one question about every branch needed the closest 14 | Slightly more tokens |
| Chroma for FAQs | Keeps text, category and embeddings together, and saves them | FAISS would be faster with millions of entries |
| SQLite through SQLAlchemy | No setup, and `DATABASE_URL` can point to another database | Not suited to several servers |
| No separate back end | Streamlit can call the bot directly | An API would be needed for other websites or apps |

## Assumptions

- **Several details at once:** questions already answered are skipped, but every check still runs.
- **After M1, M2 or M3:** the visitor can carry on. Changing only the budget or postcode continues the same search. Anything else starts a new one, keeping their name.
- **Property in the first message:** the bot asks for the name first, then goes straight to lane C.
- **No name given:** the bot asks once, then carries on without it.
- **Budget ranges:** the highest amount is used. Amounts under £10,000 are treated as a mistake, and the bot asks again.
- **Matches** are shown cheapest first. Resale budgets are recorded but not used as a filter, as the brief requires, so a visitor may be shown homes above their budget.
- **Contact details given before qualifying** are not saved. The bot asks for them at the proper step.
- **A second enquiry** in the same chat is saved as a second lead, without asking for contact details again.

## Testing

- **Automated tests** cover the rules, the parsers, full conversations through every lane, and 2,000 random conversations that check contact details are never requested from someone who does not qualify.
- **Evaluation** with the real Gemini: 18 of 18 scripted chats passed in the latest full run (January 2027). These are scripted chats written by the developer, so this shows that the main paths work, not that the bot never makes mistakes.
- **Sample transcripts** from that evaluation run are in [transcripts](transcripts).

Testing with the real model found problems that the automated tests could not, such as the head office number being given as a branch's number. Python now rejects any phone number that is not in the data.

## Production hardening

| Risk | What is handled now | What I would add |
|---|---|---|
| **Visitors try to override the rules** | Python makes every decision, and Gemini can only fill in a form | Regular tests with new attack messages |
| **Invented answers** | Answers use only the data found, otherwise the office number is given. Phone numbers are checked against the data | Checks on prices and opening hours, and a review of real chats |
| **Personal data reaching Google** | Phone numbers and emails are replaced with labels first | A paid plan, as Google may use free-tier content to improve its products, and a data agreement |
| **Stored personal data** | Only qualified leads are saved, and logs leave out messages and contact details | Encryption, access control, automatic deletion and a way to handle deletion requests |
| **Gemini is slow, down or over its limit** | Three tries, then an apology that keeps the visitor's place | A paid plan and a backup model |
| **Lost leads** | If saving fails, no call-back is promised and saving is tried again | PostgreSQL, and a background job that sends leads to the sales team's system |
| **Conversations lost on restart** | Not handled: they are kept in memory | Store them in PostgreSQL, which LangGraph supports |
| **Spam and high costs** | Messages are limited to 1,000 characters | Limits per visitor, bot protection and spending alerts |
| **Out-of-date data** | The FAQ index is rebuilt when the FAQs change | A live connection to the property system. Today, the app must be restarted to load new data |
| **Problems are hard to investigate** | `bot.log` has one line per reply: chat, step, qualified and time taken. Errors are logged too | Central logs with alerts and log rotation, and tracing of tokens and cost per message |
| **Quality drops unnoticed** | The evaluation script gives a pass rate | Running the evaluation on every change |
| **Visitors unsure who they are talking to** | The page says it is an AI, and the office number is offered | Handover to a person, and accessibility testing |

## Known limitations

- Misspelled property names may not be found. The bot asks once more, then carries on as for any buyer.
- Names are still sent to Gemini, and an unusually typed phone number or email could get through.
- AI replies can vary, so a side question may sometimes be answered less well.
- The free tier allows 15 chat requests a minute, which suits a demo but not a busy website.
- Only SQLite has been tested. PostgreSQL would also need its driver to be installed.
- The bot works in English only.
