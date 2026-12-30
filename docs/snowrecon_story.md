# Plot Swipe site stories

## Schema v1

Each research lane supplies a JSON object with `_schema` equal to 1 and a `plots` dictionary keyed by exact Plot Swipe ID. The optional files are `data/snowrecon_story_facts_jp.json` and `data/snowrecon_story_facts_us.json`. An ID belongs in one file. A missing record stays automatic (Tier 2). A reviewed record (Tier 1) supplies these fields.

| Field | Contents |
| --- | --- |
| resort | name_en, name_ja, opened and closed (integer years where known), sources |
| owner_type | value from municipal, company, private, national, prefectural, unknown and sources |
| sales | Array of reviewed year, kind, url and retrieved records. Kinds are sale, municipal tender, auction or listing. |
| current_use | value, as_of and sources |
| easements | value and sources |
| history_note | Optional paraphrase, at most 140 characters, supported by the resort sources |

Use `{"unknown":true,"searched":[...]}` for unresolved facts, with at least two distinct source URLs actually searched. Missing evidence never establishes an absence of sales, rights or restrictions. Each sources array contains URL, title, kind and ISO retrieval date under keys `url`, `title`, `kind`, `retrieved`. No personal or operator names, street locations or contact details. A resort name identifies a facility. A municipal facility does not establish title to nearby parcels.

The generated file contains a shared citation index and a record per inventory ID. Tab variants use the same overrides as Getting there. Facts are context only. The live gates, votes, rank, score and inventory remain authoritative.
