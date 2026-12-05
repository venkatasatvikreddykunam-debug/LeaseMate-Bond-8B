# LeaseMate Bond 8B
![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

Built with Llama. Bond is a Llama 3.1 8B Instruct housing coordinator. It chooses listing-retrieval, Scout vision and Trace lease-evidence tools, then returns matching options with source URLs, photo IDs, verified PDF quotations and unresolved questions inside ASI:One.

Start: `/help`. Try `/add Campus room | 1200 | San Jose`, `/select L1`, then attach room photos and a text-based PDF lease. Say "I prefer apparently wide windows" or "Review this lease's subletting permission". Use `/compare`, `/status` or `/model` to inspect actual results and execution. `/search San Jose summer sublet under $1600` discovers live source citations when the provider supports it. `/url https://...` retrieves a permitted public listing page. Availability is never guaranteed. `/demo` is explicitly fictional data.

Scout uses ASI:One's vision API. Trace uses local Llama 3.1 8B with Python PDF extraction and quotation validation. These are specialist model workers in this service, not separately registered teammate agents. ACP connects ASI:One to Bond. Photos support appearance judgments, not measurements or structural safety. Quote validation proves text provenance, not legal correctness. No payments, legally enforceable contracts, or landlord consent are created.

Each sender/conversation has a private case and uploads. Files are retained in the operator's runtime until explicitly cleared or the runtime is reset; photo pixels are sent to ASI:One, and lease text is processed by local Llama. Use sample data for the hackathon. Public access is available while the operator's Colab GPU/service is running; this is not an always-on production hosting guarantee.

Bond can search rentals near a specified location across several source types, collect public property pictures and linked lease PDFs, and report missing evidence. Public documents are not assumed to be the applicable signed lease. Search coverage and advertised availability are unverified until confirmed with the property.
