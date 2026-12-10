# Official documentation findings — accessed 2026-12-10 ~15:55–16:10 UTC
Collected by a research sub-agent via WebFetch/curl of official pages. Quotes marked Q are verbatim
(a few via the WebFetch summariser; key ones cross-checked against raw HTML). Items marked UNVERIFIED were not confirmed.

## Cloudflare Workers AI
- Catalog https://developers.cloudflare.com/workers-ai/models/
- @cf/meta/llama-3.2-11b-vision-instruct — listed; tasks "Text Generation"; capabilities "LoRA|Vision|Zero data retention" (no Function calling tag). Model page: context 128,000 tokens; "$0.0485 per M input tokens, $0.676 per M output tokens"; Q "To use Llama 3.2 11b Vision Instruct, you need to agree to the Meta License" (one-time prompt "agree"). Top-level `image` field deprecated in favour of image in messages.
- @cf/openai/gpt-oss-20b — listed; "Batch|Function calling|Reasoning|Zero data retention"; 128,000 context; "$0.20 per M input tokens, $0.30 per M output tokens"; text-only; licence not stated on page (UNVERIFIED there).
- @cf/baai/bge-small-en-v1.5 — Text Embeddings; Q "transforms any given text into a 384-dimensional vector"; max input 512 tokens; "$0.0202 per M input tokens".
- Neuron rates (https://developers.cloudflare.com/workers-ai/platform/pricing/): 11b-vision "4410 neurons per M input tokens / 61493 neurons per M output tokens"; gpt-oss-20b "18182 / 27273"; bge-small "1841 neurons per M input tokens".
- Qwen on Workers AI: qwq-32b, qwen2.5-coder-32b-instruct, qwen3-30b-a3b-fp8 (Function calling, Reasoning), qwen3.8-27b (Vision Yes, Function calling Yes, 262,144 context, $0.45/M in, $3.20/M out), qwen3-embedding-0.6b. NO Qwen2.5-VL.
- Other vision-tagged: llama-4-scout-17b-16e-instruct (+Function calling), gemma-4-26b-a4b-it (+Function calling, Reasoning); image-to-text: llava-1.5-7b-hf, moondream3.1-9b-a2b. mistral-small-3.1-24b-instruct vision UNVERIFIED.
- Free: Q "Our free allocation allows anyone to use a total of 10,000 Neurons per day at no charge." Q "If you exceed any one of the above limits, further operations will fail with an error." Paid: Q "$0.011 / 1,000 Neurons".
- Limits https://developers.cloudflare.com/workers-ai/platform/limits/: text generation 300 rpm; embeddings 3000 rpm.
- JSON mode https://developers.cloudflare.com/workers-ai/features/json-mode/ supports only: llama-3.3-70b-instruct-fp8-fast, llama-3-8b-instruct, llama-3.1-8b-instruct, hermes-2-pro-mistral-7b, deepseek-coder-6.7b-instruct-awq, deepseek-r1-distill-qwen-32b. Not gpt-oss-20b nor 11b-vision. Q "JSON Mode currently doesn't support streaming."
- Data usage https://developers.cloudflare.com/workers-ai/platform/data-usage/: Q "Cloudflare does not use Customer Content processed by Workers AI to train AI models." Q "Workers AI processes Customer Content only for as long as needed to provide the service."
- REST https://developers.cloudflare.com/workers-ai/get-started/rest-api/: POST https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/@cf/...; token needs "Workers AI - Read" and "Workers AI - Edit".

## Supabase Free https://supabase.com/pricing
- Q "500 MB database size (Shared CPU • 500 MB RAM)"; Q "Free projects are paused after 1 week of inactivity."; Q "Limit of 2 active projects."; "5 GB egress"; "1 GB file storage"; max upload "50 MB"; "50,000 monthly active users".
- pgvector https://supabase.com/docs/guides/database/extensions/pgvector: Q "create extension vector with schema extensions;" (no plan restriction stated; Free availability implied, not stated).

## Render Free https://render.com/docs/free
- Q "`free`: 0.1 CPU / 512 MB RAM"; spins down after Q "15 minutes without receiving any inbound traffic"; spin-up Q "This process takes about one minute."; Q "750 Free instance hours" /month/workspace; no persistent disk; Q "Render might restart a Free web service at any time."; outbound ports 25/465/587 blocked.

## Cloudflare Pages / static assets
- https://developers.cloudflare.com/pages/platform/limits/: 500 builds/month, Q "1 build at a time", Q "up to 20,000 files on the Free plan", Q "maximum file size for a single Cloudflare Pages site asset is 25 MiB", builds time out after 20 minutes.
- Q "Requests to static assets are free and unlimited." (https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)
- Static Next.js guide: https://developers.cloudflare.com/pages/framework-guides/nextjs/deploy-a-static-nextjs-site/ — preset "Next.js (Static HTML Export)", output `out`.

## Google Cloud Vision Web Detection
- https://cloud.google.com/vision/pricing: Web Detection first 1,000 units/month free, then $3.50 per 1,000; Q "the first 1000 units used each month are free".
- https://cloud.google.com/vision/docs/setup: Q "Verify that billing is enabled for your Google Cloud project." → billing account required in setup (that free calls fail without billing: UNVERIFIED).

## HUD SAFMR
- Credential-free downloads (HEAD 200, xlsx): FY2027 https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx (4,388,722 bytes, Last-Modified Aug 31 2026); FY2026 revised https://www.huduser.gov/portal/datasets/fmr/fmr2026/fy2026_safmrs_revised.xlsx; FY2026 https://www.huduser.gov/portal/datasets/fmr/fmr2026/fy2026_safmrs.xlsx.
- API https://www.huduser.gov/portal/dataset/fmr-api.html requires Bearer token (unauthenticated → 401).

## Massachusetts license lookup
- mass.gov returned HTTP 403 to automated fetches. Search snippets (not fetched) mention an "MA Professional Licensing API" (Home Improvement Contractor data only). ALL UNVERIFIED → manual link only.

## FTC https://consumer.ftc.gov/articles/rental-listing-scams ("Last updated June 2026")
Warning signs (paraphrased): same address listed with different owner names; rent much cheaper than area; pressure to decide quickly; owner out of country/can't show unit; asks for SSN/licence photo/paystubs before you agree to rent; asks for credit-score screenshots via a specific site; payment by wire transfer, gift card or cryptocurrency; property actually listed for sale.

## Ollama (https://ollama.com/library/llama3.2, /qwen2.5)
llama3.2:3b 2.0GB, 1b 1.3GB; qwen2.5:3b 1.9GB (Qwen licence), 1.5b 986MB, 7b 4.7GB. No official RAM requirement found (UNVERIFIED).

## FTC page — verbatim check (2026-12-10, via WebFetch; curl receives HTTP 403 bot block)
Title "Rental Listing Scams | Consumer Advice"; no "Last updated" label, date "June 2026" at end of article.
- "Wiring money, sending gift cards, or paying by cryptocurrency is the same as sending cash"
- "If you can, look at the property before you sign or pay."
- "the fake owner will usually claim to be out of the country or give another excuse for not showing the property"
- "If anyone pressures you to make a decision quickly, walk away."
- "The scammer might tell you to complete an application with information like your Social Security number, a picture of your driver's license, paystubs, and other personal details."
- "If the rent is a lot cheaper than most rents in the area, it could be a sign of a scam."
- "Dealing with a private landlord? Search city or county tax assessment websites to learn who owns a property, then check the landlord's ID to be sure it matches the records."
- Report to local law enforcement, the listing website, the FTC at ReportFraud.ftc.gov and your state attorney general.
- NOT ON PAGE: mailing keys; the word "lease".

## Cloudflare Workers AI request/response schemas (fetched 2026-12-10 via WebFetch, model pages + sync-input/output.json)
- gpt-oss-20b input: oneOf {prompt,...} or {messages,...}; fields incl. `response_format` {type: json_object|json_schema, json_schema}, `tools`, `max_tokens` (default 256), `temperature` (default 0.6). Output schema: `{"type":"object"}` only — **output shape NOT documented**; no `usage` documented.
- llama-3.2-11b-vision-instruct input schema: `prompt` (required), `image` (array of 0-255 ints or binary string; "Deprecated, use image as a part of messages now."), `max_tokens`, `temperature`... No `messages` property in schema although examples use messages; image-in-messages format NOT documented. Output: `response` (string), `tool_calls`. `usage` NOT documented. One-time `{"prompt":"agree"}` licence request required.
- bge-small-en-v1.5 input: `text` (string or ≤100 strings), `pooling` mean|cls (default mean; "embeddings created with cls pooling are not compatible with embeddings generated with mean pooling"). Output: `shape`, `data` (array of vectors), `pooling`. Max 512 input tokens, 384 dimensions.
- REST envelope example: {"result": {...}, "success": true, "errors": [], "messages": []}; token needs "Workers AI - Read" and "Workers AI - Edit".
- Pricing page: Q "All limits reset daily at 00:00 UTC." Rates: gpt-oss-20b 18182/27273 neurons per M in/out; 11b-vision 4410/61493; bge-small 1841.
- "Workers AI also supports OpenAI compatible API endpoints for /v1/chat/completions and /v1/embeddings" (model coverage not stated).
