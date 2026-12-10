"""The five verification engines. Each is a pure async function over ExtractedListing + a data-source
protocol, returning a typed CheckResult whose invariants are enforced by the schema."""
