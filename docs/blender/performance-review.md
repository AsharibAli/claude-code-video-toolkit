# Directing a bounded Blender session

A director can delegate creative decisions while retaining control of time and cost. Agree on a baseline, a visible result and the limits before starting. Include what must stay fixed, such as a voice recording, an identity or the timing of a cut. Make the smallest comparison that can answer the question. For dialogue, use a short line with a pause and an audible B, M or P.

## Choose a scope

These are suggested starting points. The CLI takes the agreed limits explicitly. No level grants permission to spend.

| Level | Useful question | Suggested maximum takes |
|---|---|---|
| Sketch | Can the audience read the action? | 3 |
| Explore | Which direction of look, pose or light works? | 10 |
| Refine | Can one detail carry the idea with less movement? | 20 |
| Cinematic | Does expression, gaze and body movement hold up in motion? | 50 |
| Director | What is the strongest performance within this brief? | Agree a limit |

A take is one proposed change and its comparison. A contact sheet with several matched frames can count as one take. Agree on that unit up front. A successful render says nothing about acting.

## Try it on the kitchen

First follow the [kitchen setup](../../examples/blender-studio/README.md) through the local session start. Leave it running. In another terminal, at the toolkit root, use a new folder for the log.

```bash
LOG=scratch/glance-review
uv run tools/blender_review.py "$LOG" init --baseline examples/blender-studio/looks.jpg \
  --objective "Keep both eyes and the cup visible" --minutes 15 --iterations 5 --patience 3
uv run tools/blender_experiment.py --session kitchen examples/blender-studio/refine.json \
  --review "$LOG" --change "Try later frames as the cup clears the screen"
uv run tools/blender_review.py "$LOG" status
```

Open the sheet in the printed directory. Compare against the best saved take. Look at neighbouring frames for movement and check the full composition too. Save the selected settings alongside their source scene. If Later works, substitute the printed directory for REPORT below.

```bash
REPORT=scratch/blender-sessions/kitchen/REPLACE_WITH_ID
uv run tools/blender_experiment.py "$REPORT/report.json" --select Later \
  --critique "The cup clears the screen. Check the bright fingers in motion."
uv run tools/blender_review.py "$LOG" review 1 improve --artifact "$REPORT/sheet.png" \
  --critique "The later frame keeps both eyes and the cup visible. Next check contact."
```

Repeat with a new change until the first stopping condition. If the result already satisfies the brief, use **accept** in place of **improve**. For a manually rendered clip or another workflow, call `uv run tools/blender_review.py "$LOG" begin --change "Check contact in motion"` before the work, then review the returned take number. The experiment command with `--review` already calls begin. Never double count. Stop the session when done.

| Decision | Effect |
|---|---|
| improve | Promote the inspected artifact and reset consecutive misses |
| reject | Keep the previous winner and count a miss |
| failed | Record a failed attempt even if there is no image, and count a miss |
| accept | Save the winner and finish |
| escalate | Preserve the winner and stop for a director decision |

Stop before a new take if `stop_before_next` has a value. Limits cover elapsed time, total takes, consecutive misses (default three) and exhaustion of a positive budget. A pending take must be reviewed even after a timeout. Record why a variant failed. A plateau is a useful outcome. Keep the best artifact and its recipe, document reusable lessons and return the decision to the director.

## Where the limits apply

The private directory contains review.json, a lock and independent copies of the baseline and inspected artifacts with SHA256 hashes. Keep it outside Git. Store the scene, variant JSON, timing report and final edit in the project too. The review log cannot reconstruct missing production assets. One writer and one pending take per folder. Use status to recover after interruption. Never edit a stored winner in place.

The default budget of zero means local work only. The integrated experiment path is for local sessions. It checks the pending take and wall clock before each submission. A submitted frame can finish after the deadline. The journal cannot kill external work. For a separate approved cloud session explicitly set `--budget-cents` on init and `--reserve-cents` on begin for the entire new commitment, including setup and idle time. Both are integer US cents. Reservations remain counted even after failure. Reserve each lease once. Do not start new takes after exhaustion. Check the remaining time before launching work and cap the lease accordingly.

The journal has no credentials, never provisions and does not inspect a provider invoice. It cannot police a different folder or a process that bypasses it. Apply the [session and project spending controls](../blender-cloud-studio.md) independently, including authorisation, provider shutdown and cleanup.

For dialogue, use the [speech example](../../examples/blender-studio/README.md#check-a-line-of-dialogue) and [findings on speech timing](discoveries/speech-cues.md).
