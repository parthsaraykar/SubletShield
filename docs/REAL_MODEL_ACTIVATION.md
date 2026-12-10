# Real Model Activation (Cloudflare Workers AI)

**Status (2026-12-10): NOT ACTIVATED — no credentials have been provided. No real inference has been performed.**
Everything below is ready to run; results will be recorded here and in `REAL_INFERENCE_BENCHMARKS.md`.

## 1. Owner setup (exact steps)
1. Create a free Cloudflare account (Workers **Free** plan; do not add a paid plan).
2. Dashboard → *Account home* → copy the **Account ID** (32 hex characters).
3. Dashboard → *My Profile* → *API Tokens* → *Create Token* → *Custom token*:
   - Permissions: **Account → Workers AI → Read** and **Account → Workers AI → Edit**
     (required per https://developers.cloudflare.com/workers-ai/get-started/rest-api/).
   - Account resources: only this account. Set a short TTL if you like. Create the token and copy it **once**.
4. Create `backend/.env` (it is git-ignored; never commit it). Use your editor rather than shell history, and add
   these keys:
   - `SUBLETSHIELD_AI_ENABLED` set to `true`
   - `SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID` set to the account ID
   - `SUBLETSHIELD_CLOUDFLARE_API_TOKEN` set to the token
   - `SUBLETSHIELD_QUOTA_STRICT` set to `false` for a first local probe only (in-memory quota), or set
     `SUBLETSHIELD_DATABASE_URL` instead (see `HOSTED_DATABASE_VERIFICATION.md`).
5. **Llama 3.2 vision licence** (only needed for screenshot reading). Meta's licence must be accepted by the account
   owner, with a one-time request whose body is `{"prompt": "agree"}`. SubletShield never does this automatically.
   If you approve, run `cd backend && uv run python probe_cloudflare.py --accept-llama-license` and type the exact
   confirmation sentence it asks for.

## 2. Probes (synthetic inputs only)
`cd backend && uv run python probe_cloudflare.py [--vision]` → `docs/review/phase_02_1_logs/cloudflare_probes.json`.

| Probe | Model | What is recorded |
|---|---|---|
| text generation | @cf/openai/gpt-oss-20b | actual `result` schema, latency, usage |
| structured JSON (`response_format: json_schema`) | gpt-oss-20b | whether the JSON is valid; actual output path |
| contextual conversation analysis | gpt-oss-20b | findings, rejected quotes, completeness |
| embeddings | @cf/baai/bge-small-en-v1.5 | vector count, **dimension (expected 384)**, pooling |
| native function calling | gpt-oss-20b (`tools`) | where tool calls appear in the response; argument validity |
| vision extraction | @cf/meta/llama-3.2-11b-vision-instruct | uses documented `prompt` + `image`; actual output |
The provider parsers accept only recognised output shapes. If a probe shows a different real shape, the parser will
be updated from the recorded evidence, not from assumptions. The script's end-to-end path is tested against a
mocked transport (`test_activation_scripts.py`). That shows the script works, not that the provider does.

## 3. Results
_Pending owner credentials._
