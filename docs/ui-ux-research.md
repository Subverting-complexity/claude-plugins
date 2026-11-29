# UI and UX research

Working note behind `synergy/skills/ui-ux/SKILL.md`. The skill does not load it. It separates what was measured from what experts advise and what is a house choice, so a rule can be challenged.

## Measured

| Finding | Limit |
|---|---|
| [Weak click signals](https://www.nngroup.com/articles/flat-ui-less-attention-cause-uncertainty/) cost 22% more time and 25% more fixations (71 people). | Single-page find tasks. Wrong clicks were not measured. |
| [Hidden desktop navigation](https://www.nngroup.com/articles/hamburger-menus/) was used 27% of the time, against 48% when visible, and tasks were at least 39% slower (179 people, 6 sites). | Public sites. The penalty on mobile was smaller. |
| [59% of shops break Back in at least 1 of 4 ways](https://baymard.com/blog/back-button-expectations): 37% on overlays, 27% on filters. | Shops, not business apps. No count of participants. Part of the page came from a summary. |
| [Layout shift of 0.1 or less is good](https://web.dev/articles/cls). Shifts within 500 ms of a tap are not counted. | A web performance threshold, not a usability study. |
| [A moving progress bar made people wait about 3 times longer](https://www.nngroup.com/articles/progress-indicators/) (Nah 2004). | No sample size in the text. |
| [Low complexity and a familiar layout](https://research.google/pubs/the-role-of-visual-complexity-and-prototypicality-regarding-first-impression-of-websites-working-towards-understanding-aesthetic-judgments/) raise appeal within 50 ms. | Rates beauty, not task success. |
| [112 minimalist sites](https://www.nngroup.com/articles/characteristics-minimalism/): 96% flat, 95% limited colour, 84% white space. | Describes the style. Does not show that it works. |
| [GPT-4 feedback on 51 designs](https://arxiv.org/html/2403.13139v1): about half of the suggestions were accurate. Removing the written heuristics cut helpful findings from 38 to 14. | Older model. Figures come from a summary of the page. |
| [GPT-4o on 30 code bases](https://arxiv.org/html/2512.04262v1): fair agreement on whether an issue exists, poor agreement on severity. | Older model. Code only. |
| [GPT-4 on screenshots](https://arxiv.org/html/2507.02306v1): more layout issues found than by experts (86% against 38%), and fewer cross-screen issues (3 of 7 against 6 of 7). | 2 mobile apps. Figures come from a summary of the page. |

The last 3 rows are the reason for the check: no severity, an exact element for each finding, and a walk through the tasks.

## Observed in testing, with no published numbers

- [Single-column forms](https://baymard.com/blog/avoid-multi-column-forms) and [validation on leaving the field](https://baymard.com/blog/inline-form-validation) (Baymard).
- [1 question per page](https://design-system.service.gov.uk/patterns/question-pages/) (GOV.UK). It suits public forms. Frequent business tasks may need more on 1 screen, so the skill does not use it.

## Expert advice and standards: UX

- [Interaction cost](https://www.nngroup.com/articles/interaction-cost-definition/) counts reading, search and memory, not only clicks. [A fixed click count is not a test](https://www.nngroup.com/articles/3-click-rule/).
- [Recognition over recall](https://www.nngroup.com/articles/recognition-and-recall/), [information scent](https://www.nngroup.com/articles/information-scent/) and [system status](https://www.nngroup.com/articles/visibility-system-status/).
- [Slips](https://www.nngroup.com/articles/slips/) need limits and defaults. [Mistakes](https://www.nngroup.com/articles/user-mistakes/) need previews and undo. [Users need a way out](https://www.nngroup.com/articles/user-control-and-freedom/). [Confirm only what is serious or cannot be undone](https://www.nngroup.com/articles/confirmation-dialog/).
- [Complexity moves, it does not vanish](https://lawsofux.com/teslers-law/): the system takes it or the user does.
- [At most 2 levels of disclosure](https://www.nngroup.com/articles/progressive-disclosure/), counting the first view. [Do not hide 1 or 2 actions in a menu](https://www.nngroup.com/articles/contextual-menus-guidelines/).
- [Response limits](https://www.nngroup.com/articles/response-times-3-important-limits/) of 0.1, 1 and 10 seconds. [Filters apply at once](https://www.nngroup.com/articles/applying-filters/) only when results show in under 1 second.
- [Avoid endless scroll](https://www.nngroup.com/articles/infinite-scrolling-tips/) for finding an item. [Pagination](https://design-system.service.gov.uk/components/pagination/) does not load on scroll.
- Sideways scroll needs [visible buttons and a position](https://www.nngroup.com/articles/horizontal-scrolling/), [a fixed header and first column](https://www.nngroup.com/articles/mobile-tables/) and [a focusable region](https://adrianroselli.com/2020/11/under-engineered-responsive-tables.html).
- [Essential facts never sit only in a tooltip](https://www.nngroup.com/articles/tooltip-guidelines/). [Errors are not messages that vanish](https://www.nngroup.com/articles/indicators-validations-notifications/), and [they say how to fix the problem](https://www.nngroup.com/articles/error-message-guidelines/).
- [Wizards](https://www.nngroup.com/articles/wizards/) suit rare tasks. [Shortcuts](https://www.nngroup.com/articles/ui-accelerators/) always have a normal way too.
- [Support the 4 table tasks](https://www.nngroup.com/articles/data-tables/) and [design empty states](https://www.nngroup.com/articles/empty-state-interface-design/).
- [A drag needs a click alternative](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html), and [targets are at least 24 px](https://w3.org/WAI/standards-guidelines/wcag/new-in-22/) (WCAG 2.2 AA, a standard and not advice).

## Expert advice: UI

- [Minimalist means all that the task needs, and no more](https://www.nngroup.com/articles/aesthetic-minimalist-design/). A sparse page can still fail.
- [At most 3 text sizes and 3 contrast levels](https://www.nngroup.com/articles/visual-hierarchy-ux-definition/), and the squint test.
- [Label icons](https://www.nngroup.com/articles/icon-usability/). [1 default button for each page](https://design-system.service.gov.uk/components/button/).
- [Linear's refresh](https://linear.app/now/behind-the-latest-design-refresh): keep the density, quieten the frame, use fewer icons.
- [Vercel's guidelines](https://vercel.com/design/guidelines): design every state, do not pre-disable submit, keep the label on a loading button.

## House choices

From screens that the product owner chose as good examples: little text, help only when the user opens it, the right use of space, 1 shared look and layout, a UI that does not jump, easy navigation, a clear purpose for each part, proper dashboard cards, few highlights, 1 brand motif, and step buttons on a wide table.

From an interview with the product owner:

- Look and behaviour follow an existing product, and content follows the rules. Behaviour that loses work, misleads or blocks access does not win.
- Daily users first, as long as a first-time user can finish. Desktop first, as long as a phone works.
- The main button stays enabled. Forms save by button, switches at once. The view lives in the address.
- A review reports nitpicks and blocks only on harm. Facts are never repeated.
- Web business apps only.

Other limits are the author's choice and open to change: 1 accent, 2 weights, 3-4 summary cards, the order of the rules.

## Blind test, 29 November 2026

3 briefs, each built once with `mockup` alone and once with `mockup` and `ui-ux`. The product owner chose without the labels.

| Screen | Choice |
|---|---|
| Dashboard | Without |
| Claims list | Without |
| Claim form | With |
| Wide table | With |

The product owner gave no reasons, so the causes are the author's reading. The losing dashboard put the trend above the list that needs action, and it spread filters over 3 places. The losing list had group rows, an extra date column and an accent link on each row. The rules were changed for both.

### Round 2, same day, with the changed rules

| Screen | Choice |
|---|---|
| Dashboard, against the earlier winner | Without |
| Claims, against the earlier winner | Without |
| Staff rota, new | Without |
| Support inbox, new | Without |

The first 2 were not blind, because the earlier winner was the other version. The product owner gave no reasons. In the author's reading of the screenshots, the losing pages are flatter. Their row names are light and underlined, 2 have no navigation icons, and status has less colour. The inbox repeats the owner on each row, against its own rule. The winners use bold names, status colour, icons and filled shapes to lead the eye.

Over both rounds, the version with the skill won 2 of 8 choices: the claim form and the wide table.

### What the product owner said about round 2

- Dashboard: the chosen version shows the data with less clutter. The other one has more information, and its underlines add clutter.
- Claims: the chosen version is compact, easy to work through and makes it plain how to add lines. Its form could look much nicer. The other one splits 1 task over panels.
- Staff rota: the chosen version is more compact, but both are hard to look through, and neither is good enough.
- Support inbox: a chat beside the list helps, but the chosen version is very cluttered. The chat of the other one is better, except that all messages are in 1 block and not on 2 sides.

The skill was rewritten from this on 29 November 2026. The author read "2 sides" as the 2 speakers. Rebuilding the claims page and a new stock page then showed that editable cells with no fill do not look editable, so that rule was corrected.

For the rebuilt inbox, the product owner asked for side menus that are collapsed by default and a chat that fills slightly more of the screen. This goes against the measured cost of hidden desktop navigation, so the rule keeps the icons visible and applies only while 1 item is open.

### Round 3, the rewritten skill

A stock room that the product owner had not seen, built once with `mockup` alone and once with `mockup` and the rewritten `ui-ux`. The product owner chose the version with the skill, without the labels. The rebuilt claims, rota and inbox pages were shown with no other version, and the rules came from comments about them, so they prove less. The only change asked for was the one to the inbox.

## Not settled

- No study was found that tests whether design rules in a prompt improve a generated screen for real users. The blind tests above are 1 build for each version and 1 person, so they show a direction only.
- No study was found that compares step buttons with plain sideways scroll.
- The [Anthropic `frontend-design` skill](https://raw.githubusercontent.com/anthropics/skills/main/skills/frontend-design/SKILL.md) aims for a distinctive look. This skill aims for a familiar one, so it does not borrow that aim.
- 4 pages could not be read: NN/g on defaults, the Refactoring UI tips, Atlassian on messages, and the Impeccable anti-pattern list.
