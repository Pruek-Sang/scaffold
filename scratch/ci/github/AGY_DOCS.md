# Private document storage for AGY TEST

New PDF, Excel, CAD and IFC exports can go to a private R2 bucket of their own. Project data stays in PostgreSQL. Only the isolated test gateway receives the key. Existing exports stay in PostgreSQL and keep downloading from there. Use synthetic projects only.

## Activation

1. Create a private Standard R2 bucket named `scaffold-agy-docs`. Leave public development URLs and custom domains off. Do not add an expiration rule, because this bucket holds the documents themselves.
2. Create a token with Object Read and Write for this bucket only. Do not reuse the 3D token.
3. Store this JSON object in Secret Manager under `scaffold-agy-docs-r2`. The fields are `account_id` (32 hexadecimal characters, not an endpoint URL), `bucket`, `access_key_id` and `secret_access_key`. Grant Secret Manager Secret Accessor on this secret to the gateway runtime identity only.
4. After this code is on main, set the Actions variable `AGY_DOCS_R2_SECRET_VERSION` to the numeric version.
5. Run the isolated AGY deployment (`mode=deploy`, `agy_test=true`). Preview refuses a baseline without the new binding, so preview works again only after that deployment.

## Write mode

The Actions variable `AGY_DOCS_R2_MODE` is optional. The release sets it on the gateway and checks it on the new revision.

| Value | New exports | Downloads |
|---|---|---|
| unset or `dual` | R2 and PostgreSQL | R2, then the PostgreSQL copy if R2 fails |
| `r2_primary` | R2 only | R2 |
| `read_only` | PostgreSQL only | R2 for files already there |

Start with `dual`. It cuts downloads from PostgreSQL but not its storage. Move to `r2_primary` only after checking live downloads. Clearing the secret version while `r2_primary` files exist makes those files unavailable, so use `read_only` to pause writes.

## Live acceptance

Generate one document set and confirm that `bim.exports.metadata` has `_storage.state = verified` for each new row. Download each format and compare its SHA-256 with that record. A gateway log line that starts with `Document R2 store is off` names the field to correct and never prints a value.

PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD
