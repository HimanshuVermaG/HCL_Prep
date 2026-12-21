# 09 · Streamlit and the student experience

[← FastAPI, Pydantic and the API contract](08_FastAPI_Backend.md) · [Series map](13_System_Architecture.md) · [Git, Docker Compose and deployment →](10_Docker_and_Deployment.md)

**Outcome.** Provide a usable chat screen that lets a student check the answer, the applicable date and the supporting source.

**Before you start.** Install Streamlit and httpx in the full environment. Start with the practice API in [Guide 01](01_Project_Setup.md) or use the completed API from [Guide 08](08_FastAPI_Backend.md).

## Step 1. Plan the screen around a single question

Keep calculation and access decisions in the backend. The UI sends a question and date, displays the returned verdict and makes the evidence easy to inspect.

```text
University services                            Practice session
Apply rules as of     [ 2026-10-06 ]

Student       Do I meet the attendance requirement for CS201?
Assistant     You attended 31 of 40 classes (77.5%).
              The minimum for this date is 80%.
              [View supporting clause]  [View applied rule]
              Trace ID  9c21…

[ Ask a question about university services                     ]
```

Keep the outcome visible above any optional debug details. A student should understand whether to supply missing context, consult an office or inspect a source. Show the signed-in state clearly. For the practice demo use a single synthetic session. Never ask students to type a student ID in order to access records.

## Step 2. Create the first working UI

Save this local example as `frontend/app.py`. The developer-controlled environment variable simulates a signed-in test user. Replace it with a trusted session for a multi-user service.

```python
import os
from datetime import date
import httpx
import streamlit as st

st.title("University services")
api = os.getenv("API_URL", "http://127.0.0.1:8000")
identity = os.getenv("DEMO_STUDENT_ID")
st.caption("Practice session" if identity else "General questions only")
day = st.date_input("Apply rules as of", value=date.today())
question = st.chat_input("Ask about a policy or your own academic record")

if question:
    headers = {"X-Student-Id": identity} if identity else {}
    try:
        response = httpx.post(
            f"{api}/ask",
            headers=headers,
            json={"question": question, "as_of_date": day.isoformat()},
            timeout=120,
        )
        response.raise_for_status()
        result = response.json()
        st.chat_message("user").write(question)
        with st.chat_message("assistant"):
            st.write(result["answer"])
            st.caption(result["answer_type"])
            if result.get("explanation"):
                st.write(result["explanation"])
            with st.expander("Evidence and rules"):
                st.json(result["citations"])
                st.json(result["applied_rules"])
            st.caption(f"Trace {result['trace_id']}")
    except httpx.HTTPError:
        st.error("The request failed. Check API health and try again.")
```

For a first run with the reference API, keep Terminal A from Guide 01 open. Run only Terminal B below from the new repository. The lab recognises “Do I meet the attendance requirement for CS201?” and will refuse many unsupported phrasings.

After implementing `backend/main.py` with an `app` object, run the following in two terminals from the full project folder.

```bash
# Terminal A
source .venv/bin/activate
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```bash
# Terminal B
source .venv/bin/activate
DEMO_STUDENT_ID=S1001 python -m streamlit run frontend/app.py
```

For CS201, the practice API returns 31/40 for S1001. The full application dataset has S1001 at 30/40 and S1002 at 29/40. When testing the full API, ask for attendance first and verify the counts before asking about a policy. Omit `DEMO_STUDENT_ID` to test anonymous questions. Open [the UI](http://localhost:8501). Keep any chat history scoped to one session and clear it when identity changes. See [Streamlit chat input](https://docs.streamlit.io/develop/api-reference/chat/st.chat_input).

## Step 3. Make the evidence readable

Replace the raw citation JSON with a compact rendering function. This snippet assumes the Streamlit import from Step 2. Put this helper above the chat input and call `show_citations(result["citations"])` in the evidence expander. Continue displaying numeric results exactly as returned by the API.

```python
def show_citations(citations):
    for item in citations:
        location = []
        if item.get("section"):
            location.append(f"Section {item['section']}")
        if item.get("page"):
            location.append(f"Page {item['page']}")
        st.text(item["title"])
        st.caption(" · ".join(location))
        st.caption(f"Version {item['version']} · Effective {item['effective_from']}")
```

If you link to sources, resolve `doc_id` against approved source metadata. Avoid URLs invented by the model. Hide internal traces from unauthorised users. Keep the trace reference available for support.

## Step 4. Handle reruns and failure states

Streamlit reruns the script when widgets change. The minimal example shows one exchange. For chat history, store validated, display-safe results in the current session. Keep the original date and trace with each message. Display old entries on rerun without repeating the HTTP request.

```python
if "messages" not in st.session_state:
    st.session_state.messages = []

if st.button("Clear conversation"):
    st.session_state.messages.clear()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["text"])
        if message.get("as_of_date"):
            st.caption(f"Rules as of {message['as_of_date']}")
```

Append user and assistant messages once after a valid exchange. Clear history on logout or identity change. Never put student answers in a shared application cache. Add an in-progress indicator while waiting, a short timeout message and a retry button that only resubmits on an explicit click. Validate JSON before indexing fields. A server traceback or unfiltered HTML should never be displayed.

| Answer type | What the student should see |
|---|---|
| `retrieved_fact` | Direct answer and a readable citation |
| `calculated` | Verdict, counts, rule and explanation |
| `clarification_needed` | A focused follow-up question |
| `not_found` | The exact unsupported-information message |
| `refused` | Short reason with no personal details |
| `conflict_flagged` | Both source references and the issuing office to contact |

## Step 5. Rehearse the demonstration

1. Submit the attendance question with the date set to 6 October 2026 before the practice upload.
2. Upload the circular using Guide 01. Submit the same question and inspect the changed minimum.
3. Choose 31 July 2026 and verify that the earlier rule returns.
4. Restart the UI without `DEMO_STUDENT_ID`. Check that personal requests reveal no data.
5. Test keyboard-only operation, a small window and long titles. Ensure colour is never the only indicator of a decision.

**Pass condition.** Each submission results in one request. Students can tell which rule applied and why, and a lost connection produces an actionable message instead of an incorrect policy answer.

---

[← FastAPI, Pydantic and the API contract](08_FastAPI_Backend.md) · [Series map](13_System_Architecture.md) · [Git, Docker Compose and deployment →](10_Docker_and_Deployment.md)
