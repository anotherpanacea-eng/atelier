---
name: image-api-workflow
description: Plan image API projects with downscaled ideation, selection, and maximum-quality batch finals. Use for prompt-list generation and API-credit image workflows across providers and agent harnesses.
---

# Image API workflow

Explore at reduced resolution, review results, and generate selected finals at maximum quality through the provider's batch service where supported. Preserve the user's provider, model, and artistic direction.

## In Atelier: reference only, with logged exceptions

Atelier makes pictures with code, mark by mark. Generated images are references only and never enter a plate, except in a route that logs every generator call and is checked by its own tool (the design handoff, CalvinoBench's enhanced division). The design-rebuild route traces a generated design into a print file, which is never a plate. All such pictures are labelled with the image model and never compete with pure code.
Routes: [design handoff](../../docs/routes/design-handoff.md), [CalvinoBench's enhanced division](../../docs/calvinobench/enhanced/README.md), [design rebuild](../../docs/routes/design-rebuild.md).

Outside those routes, don't load a generated image into a painter's script, trace it, sample its
colors into a picture, or hand it to a painter as the picture. Use it only as a reference the owner
looks at, such as a composition idea or a paint-quality target, and keep it outside the painter's
empty folder. This skill's spending rules apply to every route.

## Establish the project

Verify current official provider documentation for the chosen model, supported dimensions, quality controls, output formats, batch endpoints, pricing, and usage reporting. Provider-neutral does not mean API-compatible: map the workflow to the actual service rather than copying another vendor's parameters. Use available documentation and credential tools when appropriate; do not require a particular harness or plugin.

Read credentials from the provider's documented environment variables or an approved local secret store. Never print keys, put them in prompts, commit them, or ask the user to paste them into chat. Preparing a script does not authorize paid requests. Proceed within existing generation authorization; resolve the spending scope before an unbounded run. Keep project artifacts in the user's chosen location using ordinary inspectable files.

## Downscaled ideation

Preserve the final aspect ratio while reducing dimensions to a supported preview size. Use a moderate quality setting unless the brief needs a higher-quality preview. Make model, dimensions, and quality configurable, and label each preview with its actual settings. Do not assume quality labels or numeric ranges transfer across providers.

Sample a few representative prompts before expanding a large list. Keep stable IDs, prompt text, settings, and reported usage alongside images. Provide a contact sheet or simple gallery when it helps selection. Revise prompts based on visible results and retain the relationship between original and revised drafts.

Save selected prompts in a text file (one per nonblank line) or small JSONL file with stable IDs. Obtain selections before finals unless the user has already selected or delegated selection; do not automatically promote every draft.

A final is a new generation and may differ in composition. If exact preservation matters, use a supported edit, reference-image, seed, or upscale workflow as appropriate; verify its limitations and batch availability. Never promise reproducibility from a seed without provider support.

## Maximum-quality finals

Use the chosen model's highest supported quality for selected prompts, and the requested final dimensions and format. Target 4K for 16:9 deliverables when supported and useful; respect other aspect ratios and requested resolutions. Disclose experimental settings or native-size limits. Do not silently replace unsupported settings, upscale, or downsize a failed request.

Prefer the provider's asynchronous batch service for finals when the model and operation support it. Verify its actual prices, completion window, and retention/download requirements. If no batch service exists, explain that limitation and prepare serial or bounded-concurrency requests within the existing spending scope. A loop is not a discounted Batch API; do not claim batch savings without documentation.

Prepare and inspect requests before submission. Assign unique stable item IDs and match responses by those IDs rather than result order. Persist the remote job ID immediately, then support status checks and collection without resubmitting. Record terminal status, per-item errors, expiration, and cancellation. Do not promise that cancelling a job or encountering exhausted credit stops all queued or already-running work immediately.

Save numbered images in the actual returned format, decoding bytes or downloading provider URLs as documented. Collect expiring URLs promptly. Save prompt, model/version, requested and effective settings, job/request IDs, reported usage, and status in a plain JSONL ledger. Keep image payloads and credentials out of logs. Separate drafts from finals.

Resume recorded successes without overwriting or regenerating them. Reconcile uncertain submissions and timeouts using remote IDs/status before retrying. Use documented idempotency support where available, but do not promise exactly-once billing.

## Costs and failures

Report per-result and cumulative estimated cost using the provider's actual billing units: tokens, images, pixels, compute time, or other documented units. Apply batch discounts only where verified. Include input, output, and additional fees where calculable; label exclusions and distinguish estimates from provider billing. Do not hardcode another vendor's rates or infer token consumption from dimensions.

Preserve raw reported usage. Missing usage means unavailable, not zero; identify incomplete totals. For asynchronous jobs, report per-image usage when results become available rather than implying it arrives at submission. Warn before launch when an estimated budget limit cannot strictly cap in-flight charges; do not present a local counter as a provider spending cap.

Bound retries of documented transient rate-limit/server failures with backoff, jitter, and Retry-After when supplied. Avoid stacking SDK and application retry loops. Stop on non-retryable authentication, invalid-request, moderation, quota, or exhausted-credit errors according to that provider's documented codes. Do not assume all HTTP 429 errors are transient. Retry only reconciled failed items within the existing authorization; report partial success clearly.

## When building a runner

Provide configurable provider/model, quality, dimensions, input/output paths, a sample limit, dry-run, resumability, and batch submit/status/collect state where supported. Ignore blank prompt lines and retain stable numbering. Dry-run makes no paid generation or job submission. A workflow-only request does not require implementing a runner.

Verify parsing, dry-run behavior, result matching, and resume handling without paid requests. Paid smoke tests require authorization. Deliver commands, artifact locations, completed work, known costs, unresolved items, and pending job IDs/status. Never claim images or billed costs were verified without actual evidence.
