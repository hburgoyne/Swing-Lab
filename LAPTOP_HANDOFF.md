# Swing Lab laptop handoff

Start from hburgoyne/Swing-Lab, branch `data/private-ingest`. Complete the local intake and first evaluation run. The cloud agent prepared code and the private bucket but could not see the Mac. No upload or real-data result was verified. Use the source directory, bucket and account suffix in the private kickoff message. Keep them out of Git.

## 1. Establish state without losing work

- Inspect git status, remotes and local instructions. Fetch origin. Use a clean worktree based on origin/data/private-ingest if needed. Preserve all local changes. Check for newer main or Muse work, including open PRs and local branches. Reuse existing GolfPose adapters and results when available. Do not overwrite another agent's work.
- Read README.md, MUSE_HANDOFF.md and BENCHMARK.md. The Muse order describes intended experiments, not proof that commands exist. Run `python3 -m unittest test_ingest_private -v`. Use an isolated environment and run the repo tests after installing its requirements.
- Architecture is private S3 objects plus JSON manifests, local processing and Git for code. Use existing IAM credentials. No Supabase, Cognito, backend, external model service or new compute resources.

## 2. Verify the release and inventory it locally

Inspect the folder without modifying it. Confirm whether this actually is GolfPose, what release it is and whether it is complete. Read the license and any supplied grant. Internal research permission does not imply redistribution. Confirm private cloud storage is consistent with those terms. Keep identifying details, labels, logs, crops, manifest files, experiments and credentials outside Git and any synced public directory. Do not execute bundled scripts or load unsafe serialized objects.

Set SOURCE to the absolute source directory and BUCKET to the bare bucket name supplied privately. Check disk space. Use a fresh run directory.

```sh
umask 077
mkdir -p "$HOME/private/swing-runs"
RUN=$(mktemp -d "$HOME/private/swing-runs/intake.XXXXXXXX")
python3 ingest_private.py "${SOURCE:?}" --manifest "$RUN/inventory.json"
shasum -a 256 "$RUN/inventory.json"
```

The inventory hashes each file and checks ZIP CRCs. Its own SHA-256 is the batch ID. Compare with publisher checksums if available. Review hidden files, unrelated files and licensing before transfer. If needed, stage only the authorized release in a separate private folder and regenerate the inventory. Prefer one canonical copy, not both an archive and its entire extraction. Keep the original intact. Check ZIP paths, expansion and symlinks before extracting to a fresh private location.

## 3. Upload and verify

Use AWS CLI v2 with a local authenticated profile. Verify identity with STS against the expected account and confirm the bucket in us-west-2. Never paste keys into chat. Check existing intake manifests and compare hashes to avoid duplicating work. If access is missing, continue local analysis and report the exact missing permission or login step.

```sh
aws sts get-caller-identity --query Account --output text
aws s3api get-bucket-location --bucket "${BUCKET:?}"
python3 ingest_private.py "$SOURCE" --upload "$BUCKET"
```

Keep the folder unchanged during sync. The script checks bucket ownership and public access blocks, syncs raw/golfswing/<batch>/ and writes intake/<batch>.json after comparing object names, sizes and a second local inventory. It does not independently verify every remote byte. Download the small manifest privately and compare with the local one. Verify SHA-256 on a downloaded sample or the full archive as practical. Multipart ETags are not file hashes. Investigate mismatches before using a batch. Never delete existing data to resolve them.

## 4. Start processing, even if upload is blocked

- Determine actual annotation format, coordinate system, calibration, frame rates, participant and swing identifiers, view layout and missing data. Count distinct participants, events and valid same-event pairs. Do not infer synchronization from similar poses or filenames alone.
- Follow MUSE_HANDOFF.md for the detailed two-view geometry protocol. First audit and pair, then run five eligible swings or all if fewer. If the CLI is absent, implement the smallest tested adapter for those steps on a new local branch. If this is another release, document its actual capabilities instead of forcing the GolfPose schema.
- Inspect wrist and club landmark availability and visibility. Separate results obtained from supplied annotations from actual video tracking. Report units, missingness, reprojection residuals and independent 3D error only where supported. Record why excluded cases failed. If the smoke test passes, proceed to the full local benchmark and timing/placement stress tests within machine limits.
- Keep splits grouped by golfer with seed 42. Preserve any official test split and prevent overlap. Reserve coaching evaluation for independent expert labels. Do not treat model-generated advice or pose labels as coaching ground truth.
- Save versioned private JSON summaries, split assignments and any dense arrays under the run directory. Record batch ID, code revision, environment, parameters and checksums. Upload permitted derived outputs to a fresh derived/<batch>/<run-id>/ prefix only after the source batch is verified.

## 5. Report back

Give the user a private summary of release integrity, S3 verification scope, counts, usable views, measurement errors, limitations, local paths and next experiment. Separate measured results from proposed work. If code changed, run tests, inspect the staged diff for private material and commit only original code, synthetic tests and permitted documentation. Leave a reviewable branch. No raw or identifying data in Git.
