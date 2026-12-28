# Stress a UI component

Choose the smallest affected workflow. Reproduce an extreme case in a disposable fixture with invented data. Keep switches and fixture records out of production. Identify a recoverable end state and the control that should own focus. Compare the same content and action before and after the change. Run only the relevant profiles.

~~~sh
loomix ui-stress --input examples/ui-stress.json --plan
loomix ui-stress --input examples/ui-stress.json
~~~

The [example](../examples/ui-stress.json) describes a filter at a narrow width. Use the returned case keys to drive a local harness or a manual session. The CLI verifies observations. It does not inject events or capture screens.

## Content and late loading

- **content** requires longest-label, unbroken, empty and large-number. Use the longest approved translation including script direction, a string with no break opportunities, absent optional values and the widest localized number. Try enlarged text, a narrow surface and the least forgiving state. Check reading order, clipped controls, internal overflow and whether the primary action is still reachable.
- **loading** requires late-data. Place a pointer on the intended control. Change fonts, image availability or the response timing. Verify the same logical target remains under that point through activation. Capture the worst moment, including any transient swap. Reserve space or stabilize the target while loading. Repeat with keyboard focus.

## Interrupted movement

Add `gesture` for a moving surface. Define the focus and state outcomes of reverse, release, recapture and escape. Use `--plan` before collecting data. For each action record normal and reduced motion at early, middle and late points, giving 24 observations. A reasonable first sweep uses 10%, 50% and 90% of travel. For reduced motion test the equivalent input and cancellation states even if the animation is removed.

Reverse direction, release across the decision threshold, grab the moving surface again and cancel by keyboard. Confirm that pointer tracking, position, scrim, focus, semantic state and any completion callback agree. Check slow and fast release, lost capture, scroll competition and a second gesture. Prevent double actions. Preserve native platform behavior and alternative controls. For an issue, record a minimal replay and the frame trace around the interruption. Use [motion](motion.md) to correct the transition and [accessibility](accessibility.md) to check alternatives.

## Record observations

Use the exact fixture keys. Keep packets within 1 MiB. Revision, renderer, component and width identify one fixture. Use a separate packet per target, device, layout or input variant. The frame budget in milliseconds comes from the target display and project requirements. Set a continuity tolerance of 0 to 4 logical pixels for measurement noise. Use independent state and focus expectations for each profile or gesture action. IDs are short lower-case labels.

Each observation records width, actual focus and state, visibility, hit testing and worst overflow in pixels. Late data also needs the pointer [x,y], before and after rectangles [left,top,width,height] in the same coordinate space and same_target from a real identity check. Gesture keys look like `reduced/middle/recapture`. Add before_px and after_px at the same instant on the motion axis, frames_ms with 1 to 512 positive intervals and reduced_respected from checking the platform preference. For a stationary transition measure the response frame. Do not substitute zeros for missing traces.

Exit 0 indicates a plan or clean supplied samples, 1 flags a finding or missing case, and 2 signals invalid input. Missing focus, dropped frames and jumpy recapture are separate findings. Compare [rendered colors](render-audit.md) separately. The local result cannot certify the device, validate a fabricated trace or authorize delivery.

## A release can have two correct outcomes

Keep the default `focus` and `state` for every requested action. An optional exact case key in `outcomes` overrides both fields for just that motion mode, phase and action. For a drawer that settles open beyond a threshold, keep `"release": {"focus":"handle","state":"closed"}` and add `"normal/late/release": {"focus":"apply","state":"open"}`. Add `"reduced/late/release"` separately if the same threshold applies there. Select thresholds from the interaction contract before collecting observations. A misspelled key, a missing default or a partial override is invalid. The same 24 observations are required.
