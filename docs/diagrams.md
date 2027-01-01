# Design diagrams

These show how the chatbot is built. The conversation flow itself (lanes A-E) is in the supplied `flowchart.png`, which is the source of truth, so it is not redrawn here.

**The main idea:** Gemini understands what people say. Python makes the decisions.

## 1. Architecture

What the main parts are and how they connect.

```mermaid
flowchart TB
    visitor(["Visitor"])

    subgraph app["Our application (Python)"]
        ui["Chat screen<br/>Streamlit page or command line"]
        bot["Chatbot<br/>LangGraph"]
        rules["Rules and lookups<br/>plain Python"]
        memory["Conversation memory<br/>LangGraph state"]
    end

    subgraph data["Our data"]
        csv[("Properties and<br/>seller coverage<br/>CSV files")]
        chroma[("FAQs<br/>Chroma")]
        leads[("Leads<br/>SQLite")]
    end

    gemini["Google Gemini<br/>chat and embedding models"]
    sales(["Sales team"])

    visitor <--> ui
    ui <--> bot
    bot <--> memory
    bot <--> rules
    bot <--> gemini
    bot <--> chroma
    rules <--> csv
    bot -->|"qualified leads only"| leads
    leads --> sales
```

## 2. Agent control flow

What happens to every message. Blue steps use Gemini, green steps are plain Python.

```mermaid
flowchart TB
    start(["Visitor sends a message"])
    hide["HIDE CONTACT DETAILS<br/>Swap phone and email for<br/>PHONE and EMAIL labels"]
    understand["1. UNDERSTAND<br/>Pull out details and<br/>spot any side question"]
    side{"Side question?"}
    answer["2. ANSWER<br/>Gemini picks a tool"]
    faq["Tool: search FAQs"]
    prop["Tool: look up a property"]
    decide["3. DECIDE<br/>Validate details, apply the rules,<br/>choose the next step"]
    reply["4. REPLY<br/>Side answer, if any,<br/>plus the next message"]
    finish(["Wait for the next message"])

    start --> hide --> understand --> side
    side -->|"yes"| answer
    side -->|"no"| decide
    answer <--> faq
    answer <--> prop
    answer --> decide
    decide --> reply --> finish

    classDef ai fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef code fill:#dcfce7,stroke:#15803d,color:#111827
    class understand,answer ai
    class hide,side,faq,prop,decide,reply code
```

Python keeps the real phone number and email inside our application and uses them only in lane E, after the visitor qualifies. Gemini sees only the labels.

If Gemini fails, the bot retries. If it still fails, it apologises and stays on the same step.

## 3. Sequence: an FAQ asked mid-flow

The bot has just asked a new-build buyer for their budget (step A1). The visitor answers and asks a side question in the same message.

```mermaid
sequenceDiagram
    actor V as Visitor
    participant B as Chatbot (LangGraph)
    participant G as Gemini
    participant C as Chroma (FAQs)
    participant P as Python rules

    Note over B: Current step: A1 (budget)
    V->>B: "About 1.5 mil. Are you open Sundays?"
    B->>G: Understand this message
    G-->>B: Budget 1,500,000 + side question
    B->>G: Answer the side question
    G-->>B: Use the FAQ search tool
    B->>C: Find the closest FAQs
    C-->>B: Opening hours FAQs
    B->>G: Answer using only these FAQs
    G-->>B: "Only Chelsea, 11 am to 3 pm"
    B->>P: Check the budget
    P-->>B: At least £1M, so go to A3
    Note over B: Current step: A3 (postcode)
    B-->>V: Sunday answer + "Postcode of your location of interest?"
```

If the visitor had asked only the side question, the step would stay at A1 and the bot would ask for the budget again.

## 4. Data flow and trust boundaries

Where data goes, and where it crosses between areas we trust differently. Dotted arrows carry personal data.

```mermaid
flowchart LR
    subgraph untrusted["UNTRUSTED: the internet"]
        visitor(["Visitor"])
    end

    subgraph trusted["TRUSTED: our application"]
        hide["Hide phone<br/>and email"]
        bot["Chatbot"]
        check["Python checks<br/>validate everything"]
        ref[("Properties, coverage<br/>and FAQs<br/>no personal data")]
        leads[("Leads<br/>name, phone, email")]
    end

    subgraph external["EXTERNAL: Google"]
        gemini["Gemini"]
    end

    sales(["Sales team"])

    visitor -.->|"messages"| hide
    hide -.->|"phone and email"| check
    hide -.->|"message with labels"| bot
    bot -.->|"message with labels"| gemini
    bot -->|"replies"| visitor
    gemini -.->|"extracted details"| check
    ref -->|"facts"| check
    check -->|"next step"| bot
    check -.->|"qualified leads only"| leads
    leads -.->|"call back within 24 hours"| sales
```

| Crossing | Risk | Protection |
|---|---|---|
| Visitor to chatbot | Fake details, or attempts to override the rules | Python validates every value and applies every rule |
| Chatbot to Gemini | Personal data leaves our system | Phone and email are replaced with labels first. Names and unusually typed details can still get through, so use made-up data on the free tier and review Google's data terms before going live |
| Gemini to Python checks | Gemini may misread or invent something | Its output is treated as a suggestion and checked before use |
| Python checks to leads | Storing details of people who did not qualify | Saved only after the visitor qualifies and gives contact details |
