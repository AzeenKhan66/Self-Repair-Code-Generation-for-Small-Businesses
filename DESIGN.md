# SRDS Workspace Design

The workspace guides a client from a project brief to a confirmed requirement list. These initial tokens and layouts apply to the first milestone.

## Layout and interaction

- Draw from the [HackSphere dashboard plan](https://github.com/mrismail-m/hack_sphere_final#1-overview-and-the-core-rule), especially its focused questions, quick human decisions, and workflow trace.
- Use a searchable recent project list on desktop and a collapsible project list on narrow screens.
- Keep the working area focused on the current task. Arrange the brief, clarification, and review stages in the order the client completes them.
- Put the stage tracker in the overview panel. Start intake with the brief so type detection can respond as the client writes. Show brief-writing guidance beside intake and activity beside saved projects.
- Infer Booking or Inventory from a clear brief. Show the detected type and let the client override it. Leave ambiguous briefs unselected when there is no manual choice.
- During clarification, highlight one question at a time with its requirement ID, agreement score, suggested answers, and a free-text option. Show how many questions remain in the current round.
- Show the project stage and provider mode beside the project title. Use the adjacent activity panel for dated workflow events on wide screens and place it below the main content on smaller screens.
- In review, place each requirement's status and agreement score beside its text. Make the final confirmation an explicit action above the latest activity.
- Keep the action that advances the current step visible. Preserve unsent field values on validation and request errors.
- Pair confidence percentages with readable status names and expose pending answers and assumptions in text.

## Tokens

| Role | Value |
| --- | --- |
| Canvas | `#E9EBF4` |
| Surface | `#FFFFFF` |
| Navigation | `#E2DEF0` with standard text, `#F1EEFF` for the list, and a white surface with an accent edge for the selected project |
| Text | `#23263E` |
| Secondary text | `#475569` |
| Border | `#D7DFEA` |
| Control border | `#78869D` |
| Action | `#5142B7` |
| Action hover | `#3F328E` |
| Selected surface | `#F1EEFF` |
| Overview panel | `#272448` to `#423779` gradient with white headings and `#E3DFF2` supporting text |
| Navigation secondary text | `#4E4865` |
| Attention | `#854400` on `#FFF1D6` |
| Success | `#166344` on `#E4F5EC` |
| Error | `#9F2038` on `#FDE9EE` |
| Body typography | Segoe UI Variable Text with system sans-serif fallback |
| Heading typography | Segoe UI Variable Display with system sans-serif fallback |
| Identifiers | IBM Plex Mono with system monospace fallback |
| Type scale | 12, 13, 14, 16, 17, 20, 24, and 30–44 px for page titles |
| Spacing | 4, 8, 12, 16, 24, 32, 48 px |
| Radii | 8, 12, 16 px |

## Guardrails & Negative Constraints

- Use shared tokens for color, typography, corners, and spacing.
- Maintain visible focus, labeled controls, and text and control contrast at WCAG 2.1 AA. Use 44 px minimum targets for touch controls.
- Support 360 px-wide layouts without horizontal scrolling. Announce validation errors and stage changes through accessible status messages.
- Respect reduced-motion preferences and avoid motion on repeated keyboard actions.
- Use brief transitions on step changes and show activity animations only while work is in progress.
- Display only backend-reported progress. Identify demo responses and show future stages when their status helps the client understand the handoff.
