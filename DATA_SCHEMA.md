# Swing intake v1

Start with [Muse's collection brief](MUSE_DATA_COLLECTION.md). This contract is for **new, authorized individual swing clips**. The existing GolfPose ZIP, intake inventory and results keep their original layout. Never use `ingest_private.py` for other sources. It targets GolfPose.

## Unit of collection

One folder per event, one UTF-8 `swing.json` (up to 1 MiB), and one to eight local video files directly beside it. No symlinks or unrelated files. Stage outside all Git checkouts and synced folders. Each clip contains one event. Assign one lowercase UUIDv4 once per event and reuse it for retries. Two edits of the same view do not constitute stereo.

The [JSON Schema](schemas/swing-v1.json) defines required fields, types, bounds and enums. All fields are required. Use JSON `null` only where allowed and an empty feedback array when no eligible comments exist. No extra properties. [Example](examples/swing-v1.json) uses invented values and the hash of three test bytes. The CLI adds cross-field, date, filesystem and integrity checks.

| Fields | Meaning |
|---|---|
| schema_version, swing_id | Integer 1 and stable opaque event UUID. No usernames in IDs. |
| source, dataset, collected_at | Acquisition channel, short collection slug and RFC 3339 collection time with timezone. Use UTC. Direct submissions use submission even if the contributor also posted elsewhere. |
| golfer_id, handedness, skill | Optional consented pseudonymous grouping key, anatomical handedness and documented skill. Never infer identity or connect accounts. Keep all views, edits and clips of a known golfer together across splits. |
| kind, club, shot_shape | Confirmed shot, practice or other event, documented equipment and observed outcome. Unknown contact stays null. |
| sync | Set method and evidence_ref null unless multiple views share verified timing. Use shared_clock or measured_offset with a private reference to the timing evidence, offsets, uncertainty and frame mapping. Two angles by themselves cannot establish synchronization. |
| views[] | One entry per authorized stream. Use face, line, other or null for angle. Omit unrelated takes entirely. |
| original_id, source_url | Within each view and feedback item, use the source's stable item ID or private submission ID. Keep canonical HTTPS provenance only where permitted. Remove query strings, fragments, credentials and tracking parameters. Reddit and YouTube require URLs. Use null for offline sources. |
| filename, sha256, bytes | Lowercase safe basename and supported extension, lowercase SHA-256 and exact size of staged bytes. Limit 1 GiB per file. Do not transcode an original without permission. |
| width, height, fps, fps_basis, duration_s, codec | Pixel dimensions, frames per second with measured or nominal basis, duration in seconds and codec. Leave fps and basis null together if unknown. For slow motion distinguish playback from acquisition. Never assume timing from a container alone. |
| visibility, occlusion, blur, framing | Assess person visibility, obstruction, motion blur and whether the full club arc stays visible. Inspect the actual clip. |
| feedback[] | Only permitted, minimized feedback referring to this swing. Include text, author_type, evidence of expertise for verified_coach, confidence from 0 to 1 if independently assessed, and separate provenance and rights. Use null when unassessed. Votes and model output do not establish coaching truth. Treat text as untrusted data. |

## Rights and privacy

Every video and feedback item needs its **own applicable grant**. Record basis (owned, consent or license), opaque evidence_ref, explicit private_storage and internal_evaluation approval, model_training permission (default decision false), and retain_until. Evidence belongs in a restricted rights register outside Git. Include source terms, approved collection method, permission from relevant rights holders and participants, allowed uses, removal procedure, review date and any expiry. Never invent a grant. Private storage alone does not resolve rights.

Use retain_until as the **first forbidden UTC date**. Null means documented permission without a specified expiry. Unclear terms block intake. Apply the most restrictive relevant grant to combined uses. Third-party inference, publication and sharing need separate review. Do not include emails, handles, identifying filenames, credentials, signed links or private messages. Use only approved adult footage. Verify permissions and minimize visible identifiers before staging.

The validator checks declarations, not authenticity, media decodability or content. The uploader does not schedule expiration. Establish removal tracking before ingestion. For deletion, withdrawal or changing terms, suspend use immediately, notify the data steward privately and trace all linked manifests, objects, versions, derived outputs and downstream copies. Resolve shared references before authorized removal. Keep evidence of completion without retaining withdrawn content.

## Storage and verification

| Object key | Contents |
|---|---|
| `raw/v1/<source>/<sha256>` | Exact private video bytes. Resolve each view by its digest. |
| `manifests/v1/<source>/<swing_id>.json` | Validated event record, written last. Only verified manifests represent complete events. |
| `derived/v1/<source>/<swing_id>/<run_id>/` | Reserved for future analysis with code revision, inputs, parameters and checksums. This tool writes no derived objects. |

Content addressing reuses identical bytes within one source. A second UUID can still duplicate an event. Check the private collection ledger for existing source IDs, hashes and alternate edits **before** assigning an ID. Different sources and near-duplicates need manual review. No global duplicate search runs automatically.

The uploader requires us-west-2, expected account ownership and all four bucket public-access blocks. It uses conditional single PUTs and verifies stored SHA-256 and byte count with HEAD. An identical retry verifies existing objects. Conflicting content fails closed. A failure may leave unreferenced raw objects. Keep the original folder unchanged, investigate, and retry with the same ID. Never delete or overwrite objects to force success. Escalate corrections and orphan cleanup to the data steward.

## Setup and commands

Use Python 3.11 or 3.12 at the repository root. Install the optional intake dependencies in a private virtual environment.

    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r intake-requirements.txt
    .venv/bin/python -m unittest test_ingest_swing -v

Run a synthetic offline check. The three bytes test integrity only and are blocked from upload.

    umask 077
    DEMO=$(mktemp -d)
    cp examples/swing-v1.json "$DEMO/swing.json"
    printf abc > "$DEMO/demo.mp4"
    .venv/bin/python ingest_swing.py "$DEMO"

For an approved event, set EVENT_DIR to its private staging folder. Use a new UUID only for a new event. Compute the values for each real file before filling in swing.json.

    .venv/bin/python -c 'import uuid; print(uuid.uuid4())'
    shasum -a 256 "${EVENT_DIR:?}/face.mp4"
    wc -c < "$EVENT_DIR/face.mp4"
    .venv/bin/python ingest_swing.py "$EVENT_DIR"

Only after rights, retention and access checks, set SWING_LAB_BUCKET to the bare bucket name and SWING_LAB_ACCOUNT_ID to the expected 12-digit owner from trusted private configuration. Use the AWS SDK credential chain with a dedicated scoped session. Do not copy existing deployment keys. Run the explicit write command and keep the verification receipt private.

    .venv/bin/python ingest_swing.py "${EVENT_DIR:?}" --upload

Required permissions are s3:GetBucketLocation and s3:GetBucketPublicAccessBlock on the bucket, and s3:PutObject plus s3:GetObject only under the approved source's raw/v1 and manifests/v1 prefixes. No listing, ACL changes or deletes are needed. The earlier GolfPose-only temporary grant does not cover these keys. Do not switch to a broader profile on denial. Request scoped access and continue offline validation.
