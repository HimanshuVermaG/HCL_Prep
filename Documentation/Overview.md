# AI-powered university student services assistant

The project helps students find university rules and understand how those rules apply to their own records. It combines official documents with synthetic student data to answer questions about attendance, exams, backlogs and placements. Each answer should show the evidence behind it or explain what information is missing.

See [Guide 01](01_Project_Setup.md) for setup and [Guide 13](13_System_Architecture.md) for the planned architecture. The HCLTech participant brief defines the hackathon requirements.

**Fresh checkout.** Follow the [README](../README.md) and [database guide](02_Database_and_Data_Generation.md) from the repository root. The optional practice lab and the organisers’ participant brief are separate materials. The setup, CSV replay and database tests run without them.

## What works today

The [application repository](../README.md) includes the offline stack check and a validated [synthetic dataset](../reports/data_card.md). After import, the local SQLite database contains 32 students, 2 programmes, 2 batches, 6 courses, 96 attendance rows and 100 exam results. [Guide 02](02_Database_and_Data_Generation.md) explains how to check or rebuild it. The [official document register and policy rules](03_Document_Processing.md) still need university sources.

**Choose the matching example.** S1001 attended 31/40 classes in the practice lab and 30/40 in the application dataset. The example below uses only the lab’s fictional rules.

## What the assistant should do

Consider a student who asks, **“Do I meet the attendance requirement for CS201?”** In the fictional practice dataset, the student attended 31 of 40 classes. Python calculates 77.5% attendance. A fictional circular replaces the original 75% minimum with 80% from 1 August 2026.

| Date the student asks about | Applicable rule | Answer |
|---|---|---|
| 31 July 2026 | Regulation, section 7.2 (`student-assistant-lab/examples/regulation.txt`) | Yes. 77.5% meets the 75% minimum. |
| 1 August 2026 | Circular, section 1 (`student-assistant-lab/examples/circular.txt`) | No. 77.5% falls short of the new 80% minimum. |

The record stayed the same. The rule changed. The assistant must explain which clause applies on the requested date and limit its conclusion to attendance unless it can verify every other exam condition.

## Documentation index

| Guide | What you’ll learn |
|---|---|
| [01 · Project setup](01_Project_Setup.md) | Run the practice API and prepare a Python environment. |
| [02 · Database and data generation](02_Database_and_Data_Generation.md) | Create the SQLite tables, generate synthetic records and validate CSV imports. |
| [03 · Document processing](03_Document_Processing.md) | Register official sources, extract PDF text and ingest updates while the service runs. |
| [04 · RAG and vector database](04_RAG_and_Vector_Database.md) | Find relevant passages with BGE embeddings and ChromaDB, then verify citations. |
| [05 · Ollama and LLMs](05_Ollama_and_LLM.md) | Run Qwen locally, design prompts and validate structured model responses. |
| [06 · LangGraph and agents](06_LangGraph_and_Agents.md) | Route questions to authorised tools and test each workflow branch. |
| [07 · Rule engine](07_Rule_Engine.md) | Resolve conflicting policies, calculate eligibility and test hypothetical changes. |
| [08 · FastAPI backend](08_FastAPI_Backend.md) | Implement the five required endpoints and six answer types with Pydantic. |
| [09 · Streamlit frontend](09_Streamlit_Frontend.md) | Display answers, dates, sources and explanations in a student-facing interface. |
| [10 · Docker and deployment](10_Docker_and_Deployment.md) | Package the services, preserve data across restarts and prepare a Git release. |
| [11 · Evaluation and testing](11_Evaluation_and_Testing.md) | Build a 20-question evaluation set and compare accuracy, latency and token use. |
| [12 · AI security and guardrails](12_AI_Security_and_Guardrails.md) | Protect student records, handle untrusted documents and review audit logs. |
| [13 · System architecture](13_System_Architecture.md) | Trace a request end to end, check requirements and rehearse the demo. |

## How the planned application fits together

1. **Streamlit** sends the question and optional date to **FastAPI**. For personal requests, the backend takes the student identity from trusted request context.
2. **LangGraph** routes the request. **Qwen**, running locally through **Ollama**, proposes an action. Python checks permissions before any personal lookup.
3. **ChromaDB** retrieves relevant university passages. **SQLite** supplies student records and rules. Python checks programme, batch, date and source authority before calculating a result.
4. The assistant explains the result, cites supporting clauses and returns a trace ID. If sources disagree or evidence is missing, it says so. Requests for another student’s data are refused.

## Where to begin in this workspace

| Resource | Use it for |
|---|---|
| Practice lab (`student-assistant-lab/README.md`) | Run the fictional attendance example and observe how a new circular changes the answer. |
| [Application repository](../README.md) | Follow the existing setup instructions and run the [stack check](../verify_stack.py). Use [Guide 02](02_Database_and_Data_Generation.md) for database checks and judge imports. |

## Suggested build order

1. **Verify the calculation** with Guides 01, 02 and 07. Test a student exactly at the cutoff and another one class below it.
2. **Verify the evidence** with Guides 03–05. Retrieve one real clause, open the cited page and confirm it supports the answer.
3. **Connect the application** with Guides 06, 08 and 09. Test access controls from Guide 12 as you add each personal tool.
4. **Rehearse judging** with Guides 10, 11 and 13. Start from a clean checkout, import a new student, upload an amendment and repeat the question for both dates.

The cohort meets the minimum data counts. The submission still needs at least three official public university documents and an evaluation of at least 20 questions against the integrated application. Keep real student data out of the project.
