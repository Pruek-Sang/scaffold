# Private 3D viewer copies for AGY TEST

Only the isolated test gateway can read or write viewer objects. Each request still requires a signed-in user with read access to the project and its completed run. Application code validates the project, run, specification, project title and content checksum. Cloud Run revisions use separate keys. A miss rebuilds the same viewer response from the frozen design. Loss of R2 must never prevent access to the design.

The bucket holds compressed viewer JSON, including the project label, component marks and geometry. Do not enable public access. Keep snapshots, prices, PDF and Excel files, IFC and the Lapin package in their existing paths. Use synthetic projects only.

## Activation

1. Create a private Standard R2 bucket named `scaffold-agy-3d`. Leave public development URLs and custom domains off. Configure an expiration policy for disposable copies under `viewer/v1/` in line with the test window.
2. Grant Object Read and Write for this bucket only. Use the standard Cloudflare account endpoint. Keep credentials out of the repository, browser code, issue text and workflow variables.
3. Store a JSON object containing `account_id`, `access_key_id` and `secret_access_key` in Secret Manager under `scaffold-agy-scene-r2`. Grant the gateway runtime identity secret access for this secret only. Set the Actions variable `AGY_R2_SECRET_VERSION` to the numeric version. Only the gateway in an isolated release receives the secret through `SCAFFOLD_AGY_SCENE_R2`.
4. Use the isolated AGY deployment workflow for the initial binding. Preview requires a matching baseline. Without the version variable the ordinary path stays active. To disable the store, clear the variable and release the isolated gateway again. Revoke unused credentials only after checking live revision bindings.

## Live acceptance

Open the same completed Run from two authorized devices. On a cold request, record `X-Scene-Source: generated-stored`, then `r2` on repeat. Compare response bytes and displayed marks. Verify that switching Run cannot reuse the previous scene and that a user without access cannot retrieve either object. A value of `generated-only` means the site could render but external storage has not been confirmed. Verify 2D and document downloads independently.

PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD
