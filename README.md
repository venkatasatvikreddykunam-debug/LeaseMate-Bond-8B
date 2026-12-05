# LeaseMate Bond 8B

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

**Built with Llama.** LeaseMate helps students compare housing candidates against their stated preferences and available evidence. Bond selects the needed tools; Scout assesses visible photo criteria; Trace checks lease preferences against exact PDF quotations. Python stores evidence, filters/ranks candidates, preserves uncertainty and returns results inside ASI:One through ACP.

## Live demo

- Agent: **LeaseMate Bond 8B**
- ASI:One: https://asi1.ai/ai/agent1qwemesqqgcrpqd02qnm2j8h8ah2kz873m3ktkkn300ha0gvqqv6673nf09z
- Agentverse: https://agentverse.ai/agents/details/agent1qwemesqqgcrpqd02qnm2j8h8ah2kz873m3ktkkn300ha0gvqqv6673nf09z/profile
- Live Colab: https://colab.research.google.com/drive/1Gf0Zi_LM-UuJcSgrIWj6g6EURm1YHO6m
- Public source: https://github.com/venkatasatvikreddykunam-debug/LeaseMate-Bond-8B

The link identifies the agent; the current deployment runs locally on the operator's Mac with Ollama and responds while that service and computer remain running. The clean downloadable notebook is the reproducible source of truth.

## Model and architecture

`User in ASI:One -> Bond (Llama 3.1 8B Instruct) <-> retrieval / Scout / Trace -> matching results with sources`

- Bond: actual `llama3.1:8b-instruct-q4_K_M`, configured as `leasemate-bond:8b` using `Modelfile`. Approximately 8.03 billion parameters, Q4_K_M weights. This is an instruction-configured existing model, not newly trained/fine-tuned weights. Startup checks the model metadata and fails if the model is not Llama 8B; there is no undisclosed ASI fallback.
- Scout: ASI:One vision API receives actual image pixels and requested visual criteria; responses cite stored photo IDs.
- Trace: local Llama 8B receives bounded chunks of extracted lease text. Python checks every non-unknown finding against its stated 1-based PDF page and verbatim quotation. Unverified quotations are rejected.
- Retrieval: ASI live-search sources plus a bounded HTML/JSON-LD retriever that checks robots.txt. Search completion must be confirmed. Structured citations are preferred; provider text links without annotations remain unverified leads and need independent retrieval before importing facts. Blocked/unsupported pages are surfaced; the app does not invent listing facts or bypass access restrictions.
- Specialist roles are model workers in one service, not separately registered teammate ACP agents. At least one public Bond agent uses ACP; meaningful tool execution is implemented even without independent specialist addresses.

## Colab: optional GPU deployment

Open `LeaseMate_8B_Colab.ipynb`, select **Runtime -> Change runtime type -> T4 GPU**, and run numbered cells. The notebook installs Ollama from its official source, downloads the 4.9 GB instruct model, creates the named Bond model, verifies it, runs tests, prompts for secrets, starts the backend and connects its mailbox. No model-provider account/key is needed for local Llama. An ASI:One key is used for Scout/live discovery; a separate Agentverse key registers the mailbox. Keep both private. Agentverse tokens may expire; HTTP 401 requires a current token.

The private input seed is suffixed with `:leasemate-bond8b:v1` to derive a distinct stable Bond identity. Reuse the same private input seed on future runs. No secrets are embedded in the notebook, source or model configuration.

After **MAILBOX CONNECTED**, open the printed ASI:One link. Other people with ASI:One accounts can use the same public profile/chat link; they do not need the operator's API keys. Each sender/conversation gets an isolated case. Keep the Colab GPU and process running while others test. Colab termination stops the service and deletes non-exported runtime data. Use a persistent GPU service and durable storage after the hackathon if uninterrupted availability is required.

## Exact demo path

1. `/add Campus room | 1200 | San Jose` (clearly user-supplied facts).
2. `/select L1`. Attach a room photo and text-based lease PDF to this conversation. The service confirms their IDs.
3. `I prefer apparently wide windows. My monthly budget is $1600.` Bond saves criteria, calls Scout if photos exist, and compares.
4. `/trace L1` checks the PDF's general subletting, consent, deposit and utility evidence, returning validated quotations. Or request a specific lease preference in natural language.
5. `Actually, wide windows are required.` Bond updates importance and re-evaluates candidates. Unknowns remain unresolved; an evidenced failed hard criterion excludes a candidate.
6. `/compare`, `/status`, `/model` show canonical evidence, execution history and real model identity.
7. Open the public link in another person's ASI:One account to verify access. Their `/status` must not reveal this case.

Use `/demo` only in a fresh conversation for three explicitly fictional fixtures; those are never represented as current housing availability. Live discovery (`/search ...`) and retrieval (`/url ...`) depend on provider/site availability. A discovered source is not necessarily an available listing. Monthly rent stays unknown unless supplied by the user or explicitly identified as monthly in source metadata; sales prices are not treated as rent.

## Local/persistent deployment

Install Python 3.10+ and Ollama. Run `ollama pull llama3.1:8b-instruct-q4_K_M`, then `ollama create leasemate-bond:8b -f Modelfile`. Install `pip install -r requirements.txt`. Supply environment variables using `.env.example` as a list (this script does not automatically load a .env file), then run `python -u agent.py`. Register using the SDK's localhost `POST /connect` route as in the notebook or its inspector. Do not expose the Ollama port publicly. Keep one live process for the stable seed and persist `LEASEMATE_DATA_DIR` privately. No public API-key-bearing model endpoint is required: the mailbox polls outward.

## Tests

35 automated checks pass. `python -m unittest discover -p 'test_*.py'` tests isolation, persistence, cross-thread SQLite access, deterministic filtering, unknown/conflicting evidence, invalid tool calls, citation validation and loopback download rejection. `python smoke_model.py` makes real local 8B calls for routing and lease quotation verification. It creates its own sample PDF and needs no Agentverse registration. For a stock cached model during local testing, set `BOND_MODEL=llama3.1:8b`; final Colab uses the named model.

## Data and limits

Cases are keyed by ACP sender AND conversation session. Forty conversations per runtime; 300 requests per conversation by default (operator-configurable with LEASEMATE_MAX_REQUESTS); twelve candidates per case; six stored photos per candidate (the batched discovery and preference flow reviews all six); four attachment references accepted per message; 10 MB per attachment and a 40 MB case quota; 40 PDF pages/60,000 characters with unreadable pages disclosed. Unknown evidence is not a pass. No property availability, exact photo dimensions, structural safety, legal compliance or enforceability is asserted. This is student decision support, not landlord eligibility screening. No protected personal traits are used for ranking.

Leases and photos are private: do not publish the runtime database, uploads, signed URLs, seed, keys or storage files. `/reset` returns a case-specific confirmation command before deleting only that local case and uploads.

## Submission checklist

- Register Bond on Agentverse; inspect the public profile and published AgentChatProtocol 0.3.0.
- Verify actual primary-workflow execution inside ASI:One, not merely a hello-world response. Check generic discovery separately from direct profile chat.
- Publish this source to a public GitHub repository; include the actual agent name/address, model setup and test instructions. The profile README includes both required tags.
- Record a 3-5 minute video of the ASI:One workflow. Use `DEMO_SCRIPT.txt`.
- Submit the repository, public agent link and video through the event's ASI:One submission agent. Public repository/video/submission are not created merely by running the notebook.
- Payment Protocol and Interactive Cards are optional enhancements. This implementation prioritizes evidence-backed execution. Original agreement signing, two-party approvals and simulated escrow are outside the recommendation workflow shown in the supplied diagram.

See the generated implementation report for observed tests and unresolved deployment/submission items; never present an untested item as completed.

## Sources

- Official hackpack: https://www.fetch.ai/events/hackathons/sjsu-fetch-a-thon-2026-lwmhcc0qbwrsaef/hackpack
- Llama model: https://ollama.com/library/llama3.1:8b-instruct-q4_K_M
- Fetch ACP: https://innovationlab.fetch.ai/resources/docs/next/agent-communication/agent-chat-protocol
- ASI images: https://docs.asi1.ai/documentation/build-with-asi-one/chat-completions
- ASI search: https://docs.asi1.ai/documentation/build-with-asi-one/web-search

The Llama weights remain subject to Meta's Llama 3.1 Community License and acceptable-use terms; they are not included in this source archive.

## Conversational testing update

Ordinary follow-ups now receive the last six user/assistant exchanges, current preferences, active candidate and saved verified specialist evidence. Chat memory is private to the sender/session and persisted in the runtime database. `/forget` clears chat memory without deleting candidate evidence. `/tests` provides 15 prompts to try. Greetings do not spend model credit; the 300-turn allowance is configurable by the operator. Stored evidence remains the source of truth, and historical assistant prose is not proof.

Use the same ASI conversation for follow-ups. Each new ASI conversation starts a separate case. A T4 serializes model work, so wait for each result. Scout/search may consume ASI API credit; local Bond/Trace inference uses Ollama on the host computer.

## Housing discovery and natural responses (latest update)

Ask for rental housing near any stated city, neighborhood, university or landmark, including the country when ambiguous. Bond carries budget, type and dates into the search query. It runs two complementary searches, deduplicates URLs and limits one host to three leads. Up to twelve source pages are fetched, and six same-site property links may be followed. Up to nine concrete property candidates are imported per turn; resource pages remain named leads. This is a bounded general housing retriever, not unrestricted crawling or a guarantee of geographic coverage.

Each candidate has two evidence sets: property images (up to six downloaded per candidate, with original source links and image IDs) and lease information (one linked public lease-related PDF when accessible, plus exact advertised web-term excerpts). A public document may be a template or policy; applicability and signatures remain unverified. If unavailable, Bond asks for the actual lease rather than creating a fake one. Photos may show shared amenities or exteriors. Discovery does not establish exact distance, current vacancies, or a rent without an explicit monthly source.

Normal replies use ordinary language and property names with source links. Internal execution lists and automatic verbose comparisons are removed from ordinary replies; use /status and /compare for inspection. Existing evidence remains private to the sender/conversation.

Run all 35 checks: `python -m unittest discover -p 'test_*.py'`. Live search, robots restrictions, PDFs and images depend on third-party availability. Search uses two ASI requests per turn, billed to the operator. Crawling is capped, skips private/login-only/robots-blocked pages, and does not evade restrictions.

If Colab refuses GPUs, run `python launch_local.py` after installing requirements and starting Ollama. It prompts privately for credentials, registers the mailbox and keeps the agent alive in that terminal. The same seed retains the address. The GPU notebook does not silently switch to an ASI model or a CPU runtime.

## Bond–Scout recommendation flow
Search targets 5–9 distinct homes when public sources permit; fewer verified results are disclosed. Two discovery queries replace three. All collected search photos (bounded to six per home) are stored and sent to Scout in batches of up to six images per call. Validated reports and photo IDs return to Bond for natural recommendations. A window or light preference follow-up reviews the saved homes with that prompt, reuses exact cached reports, and performs no new web search. Reports are cached by photo hashes and criteria; changing images invalidates reuse. Public source restrictions can prevent pictures or lease PDFs from being collected. The implementation uses specialist model workers inside the ACP service, not independently registered agents.
