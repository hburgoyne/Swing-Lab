# Muse · tracking and biomechanics cycle 2

Continue the existing candidate study in an independent worktree. Use the [tracker boundary](ARCHITECTURE.md). Keep the application runnable without research dependencies.

1. Repeat the reference-crop RGB and grayscale pilot with an independently licensed candidate. Verify model weights separately from code. Pin checkpoint digest, runtime and preprocessing. Preserve official test golfers and the seed-42 validation holdout.
2. Compare identical development frames, then the full development set if the pilot succeeds. Report eligible and accepted wrists, common-set median and p95 pixels, misses, swap candidates, trial and golfer means, warm latency and peak memory. Separate reference crops from detector-driven inference.
3. Provide an offline adapter returning FramePose plus synthetic tests for crop reversal, side mapping, missing observations and failure cases. Keep club points absent until a dedicated method supports them.
4. Evaluate club visibility and propose a marker-assisted baseline. On private paired recordings, assess calibration, observed timing, accepted coverage, bias and error against independently measured references. Skip unsupported stereo claims.
5. Return a PR with reproducible code and permitted methodology. Keep samples, weights and detailed metrics private. Document the next data request and any interface change.

Codex supplies grayscale recordings and calibration tooling. Start with a shared light, a measured wand and slow rehearsals. Defer coaching evaluation until independent expert labels exist.
