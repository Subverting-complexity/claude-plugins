---
name: ui-ux
description: 'The UI and UX rules for web business apps: design a clear, simple screen or flow, or review one. Trigger on UI, UX, layout, "simplify this screen", "too cluttered" or "hard to use". For a clickable page use mockup.'
---
# UI and UX

Make the screen calm and compact. A person sees in 3 seconds what it is for, what matters now and what to do next. Most screens fail because they show too much, not too little.

These rules are for web business apps, portals and internal tools. An existing product sets the colours, the components and the behaviour. Its behaviour does not win when it loses work, misleads or blocks access. Report each difference. `skills/user-facing-communication/SKILL.md` shapes what you say to the person.

## How it looks

1. **Show the exception and keep the normal case quiet.** Draw a thing only if the daily user acts on it on most visits. Full cover, a normal priority, an empty cell and an unchanged value need no mark. A count shows only when somebody must act on it. If something must be seen but is normal, it is plain grey text.
2. **1 task, 1 surface.** The parts of 1 task sit together in 1 flow from top to bottom. Do not split them over panels or boxes. Next to the navigation there are at most 2 panes, and only when the user moves through items, such as a list and the open item. Other facts open on request.
3. **Compact, with room around it.** The whole job fits on a normal desktop screen, or 1 group at a time does. Rows are 40-52 px. Space goes around groups, not inside rows. Fields are as wide as their values, and short ones share a line.
4. **Remove every mark that carries no meaning.** No underlined names, no plus sign in each empty cell, no box in a box, no button or icon repeated on each row, no checkbox on each row before the user selects, no second line that repeats the first. The whole row is the link, and it shows on hover and focus. A row action shows on hover, focus and touch.
5. **Lead the eye.** The name is bright and semibold, support is quiet, and a figure is large. Status is 1 coloured dot and word. There is 1 filled button, and the accent marks only that button, the current place and chart data. Navigation items have an icon and a word, and collapse to icons only where 1 open item needs the space.
6. **Finish the details.** Style every control, because native date fields, selects and scroll bars look unfinished. Everything on a line has the same height and base line. Join parts of 1 value, such as an amount and its currency. Borders are soft, and a strong edge shows on focus. A thing that can be clicked or edited never looks like plain text, so give it a faint fill. Dates read `13 Oct`. Use 3 text sizes, 2 weights, 1 radius and 1 spacing scale. The colours work in quiet tints, not only in black and grey.
7. **Few words, each fact once.** A title, labels and data. Explanation sits behind 1 info icon, closed until it is opened. A limit or a consequence shows by its control at the moment it matters. Never cut a label that tells 2 things apart.
8. **Nothing jumps.** 1 frame, title position and content edge on every screen. Reserve the space for messages, errors and loading.

## How it works

1. **1 screen, 1 job.** Write it as "The user comes here to ...". Order the screen by the steps of that job. Everything else is 1 click away, behind a control that names it.
2. **Work where you read.** Edit in place, add the next item under the last, and open detail beside the list. Keep the keyboard moving: Enter adds or goes on, Escape goes back.
3. **Decide for the user.** Defaults, recent choices and worked-out values. Never ask for what the system knows.
4. **Always know where you are.** The place, the active filters and the position in a long or wide list show.
5. **Keep the user's place and work.** The view lives in the address, but never personal or confidential data. Back closes an overlay first. Errors never clear what was typed. A form saves with 1 button, and leaving with changes asks first. A switch saves at once.
6. **Make mistakes cheap.** Prevent, then undo, then confirm. The main button stays enabled, and a click shows what is missing, in place.
7. **Answer at once.** Show progress after 1 second. Say a success once, quietly. An error sits by its cause and says how to fix it.
8. **Finish every state.** Empty, loading, error, no permission, 1 item, very many, very long text. Every task works on a phone and by keyboard. Text has 4.5:1 contrast, targets are at least 24 px or 44 px for touch, focus shows, and colour is never the only signal. A thing that shows on hover also shows on focus, and has a way by touch.

Read `references/patterns.md` for the parts that the screen has. Read `references/examples.md` before you design.

## Design

1. Read the product's closest screen and tokens. With no product, use the tokens you are given.
2. Write the job sentence and the steps of the main task. For each step, list the facts it needs. Those facts are the screen.
3. Build it with real-length data, and look at a screenshot at 1440 by 900.
4. Cut. Name each kind of mark that repeats, such as a chip, a count, an icon or a border. Remove it unless the daily user would miss it, then look again. Do this at least 2 times.
5. Walk the main task as a new user, by mouse and by keyboard. Put back what they would miss. Show the states and the phone layout.

## Review

Check the running screen if you can, and report what you could not see. A finding names the rule, the exact element and the change. Give no severity score, and report a repeated problem once. List harm first and nitpicks last. A finding blocks only when a user cannot finish, loses work, is misled or has no access. Change nothing unless asked. When you design, fix every finding, small ones too, and hand over the job sentence, what you left out and the open points.
