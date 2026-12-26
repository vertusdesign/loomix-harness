# Usability and accessibility audits

Define the complete journey, version, level sought, surface, affected people and applicable obligations. Use the [WCAG 2.2 Recommendation](https://www.w3.org/TR/WCAG22/) for web criteria and conformance scope. [WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) guides interpretation for non-web software and documents. Confirm local legal and procurement requirements separately with the responsible owner. Record unknowns. A sampled audit, automatic scan or contrast result cannot establish conformance.

## Walk the task

Choose realistic starting data. Walk entry, discovery, action, confirmation, interruption, failure, recovery, undo and return. At each step ask whether the person would pursue this goal, find the action, connect it to their goal and understand what changed. Include first use, experts, motor and cognitive load, language, privacy, fatigue and low connectivity. Compare a safe alternative.

Use [Nielsen's usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/) as prompts. Check visibility of progress, real-world vocabulary, control and escape, conventions, prevention, recognition, shortcuts, focus on essentials, recovery and reachable help. Treat interaction principles as testable predictions.

| Principle | Prediction and test | Limitation |
|---|---|---|
| Fitts's law | Compare time and mis-taps at different target sizes and travel distances. | Voice and focus navigation use different costs. |
| Hick–Hyman law | Test grouping unfamiliar choices. Measure decision time and wrong choices. | Hiding a frequent action can slow experts. |
| Gestalt proximity and similarity | Ask which label belongs to a value after reflow. Verify semantic grouping. | Visual grouping alone is unavailable to some users. |
| Mapping, feedback and recognition | Check that a control predicts its effect and preserves the previous choice. | Persistent context may expose private data. |
| Consistency and learned expectations | Compare a familiar platform pattern against the proposed change. | A convention can cause errors in another domain. |

## Reproduce in context

- Web. Prefer native semantics. Inspect name, role, state, relationships, heading order, status announcements and reading order. Use [ARIA APG patterns](https://www.w3.org/WAI/ARIA/apg/) for custom widget behavior. Test keyboard only, tab order, Escape, focus return, visible focus without obstruction, no trap, skip paths, alternatives to drag and target spacing. Try screen reader navigation, zoom, text spacing, forced colors and reduced motion.
- Review WCAG 2.2 AA cases against each criterion's exceptions. Examples include normal text 4.5:1 and large text 3:1 (1.4.3), essential non-text contrast 3:1 (1.4.11), reflow at 320 CSS px for horizontal writing (1.4.10), focus not entirely hidden by author content (2.4.11) and 24 by 24 CSS px target size or an applicable exception (2.5.8). Check instructions, error association and suggestions, redundant entry, authentication, timeouts, alternatives to media and flashing. Trace every step including third-party screens. [WCAG criteria and exceptions](https://www.w3.org/TR/WCAG22/)
- [Apple platforms](https://developer.apple.com/design/human-interface-guidelines/accessibility). Try VoiceOver, larger type, switch navigation, increased contrast and reduced motion. [Android](https://developer.android.com/guide/topics/ui/accessibility/principles). Check TalkBack order, semantics, font scaling and alternate input. [Windows](https://learn.microsoft.com/en-us/windows/apps/design/accessibility/accessibility-overview). Inspect UI Automation, Narrator, keyboard and contrast themes. On Linux test actual toolkit accessibility with Orca screen reader where applicable. Distinguish it from the Orca agent workspace.
- Watches and constrained displays. Verify glance time, circular edges, ambient state, input by crown or buttons where supported, truncation, outdoor contrast, wrist motion, localization and alternate phone path. Use native target sizes and units. Record unsupported features separately. Repeat on device.
- Combine automated evidence with [manual and user evaluation](https://www.w3.org/WAI/test-evaluate/). Record browser, assistive technology, OS, builds, display, locale and tested combinations. Include disabled users with consent. Never present simulated impairment as lived experience.

## Finding template

Record ID, task, state, locator, exact steps, expected vs observed effect, affected group, criterion and level or heuristic, redacted evidence, frequency basis, severity, confidence, proposed repair, owner and retest. Use blocker for no safe completion, major for serious avoidable loss or costly workaround, minor for recoverable friction. Keep suggestions separate. Keep uncertainty visible even for a high-impact risk. Retest the original path, an alternate input and adjacent paths on the final build. List exclusions and inconclusive results.
