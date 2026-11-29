# Common patterns

Read the parts that the screen has. The product's own pattern comes first.

## List or table

- The first column is the name that people search for, bright and semibold, with no underline. Other columns are quiet. Numbers align right.
- 3-5 columns. Leave out each column that repeats another one, or that the main task does not use.
- No group rows, checkboxes or row buttons at rest. `Select` in the toolbar turns on bulk work.
- Show about 10 rows, then pages or `Load more`. The header stays visible.

## Form

- 1 flow on 1 surface: the title, the short fields on 1 line, the repeated lines, the total, the buttons. No side panel for the total or the status.
- The label is above the field, small and quiet. Mark optional fields. Check a field when the user leaves it, and clear the message when the value is right.
- **Repeated lines** are rows of 1 table that are edited in place. The column header labels them once. A cell that can be edited has a faint fill and no border at rest, with a small gap to the next cell, so that it looks editable. Its edge shows on hover and focus. A cell that only shows a value has no fill. An empty cell shows what belongs there. `Add expense` is the last row and opens a new row with the focus in it. The total lines up under the amounts.
- On a phone, each line becomes a short summary that opens to its fields.
- Keep the buttons in view at the end. The main one comes first.

## Schedule or grid

- Show 1 group at a time, with tabs for the groups. A tab shows a count only when something is wrong in it.
- A cell is 1 soft tint for each kind, with 1 short label. Kinds differ in tint and in label, not in border and fill and pattern together. An empty cell is empty. Its add control shows on hover and focus.
- Totals and cover sit in 1 row, and say only what is wrong, such as `1 short`. A cover that is right shows nothing.
- Leave and other blocks are quiet text, weaker than the work.
- Weak lines between rows, none between columns. Mark today.
- Facts about a person or a cell open in a small panel when they are clicked.

## Conversation

- 2 panes: the list of conversations, and the open one. The list row has the person, the time and the subject, and 1 mark only when it needs attention. Labels, the status and the owner are not repeated on the row when the view already says them.
- Messages read as a chat: the other person on the left, the team on the right in a tint, in a centred column that fills most of the pane, up to about 960 px. The name and the time show once for a group of messages. An internal note is different in colour and says what it is.
- The header is 1 line: the subject, 1 button to finish the conversation, and 1 button that opens the details. Status, owner, labels and facts about the customer live in the details, closed at first.
- The reply box is 1 rounded field at the bottom that grows, with its tools inside it. The send button sits at its right end.

- While an item is open, the side menus start collapsed and the conversation gets the space. The navigation becomes icons, and the list becomes initials with a dot for what needs attention. Names show on hover and focus, 1 button opens each menu, and the choice is kept. The list opens by itself for a search, a selection or when no item is open. This also suits an editor, a document or a map. It does not suit a page that people only pass through.

## Wide table

1. Reduce it first: a filter, a group that opens, fewer columns or a detail page.
2. If it still does not fit, fix the name and total columns, and scroll only the part between them.
3. Show buttons that step the columns, and the position, such as `Columns 1-13 of 55`. Scroll, touch and the keyboard also work. At an end, the button is disabled.
4. A step keeps at least 1 column in view from before. Widths do not change. Headers wrap to 2 lines before they are cut.

## Filters

- 1 line, in 1 place, next to the title. Apply at once when results show within about 1 second, or else use 1 Apply button.
- A control that shows its value needs no visible label, as `All depots` does. It keeps a name for a screen reader.
- Active filters stay visible with 1 way to clear them. With no results, offer to clear them.

## Dashboard

- The title and the filters on 1 line, then 1 strip of at most 4 figures: a label, a large figure, and a context line only where the figure means nothing without it.
- If the user comes to act, the list that needs action comes next and the trend last. If the user comes to read, the trend comes first. Show the first rows and 1 link to all.

## Home page

- A hero only here: a greeting and the brand motif, with no sentence that explains the page. Cards have an icon, a name and 1 short line, and the whole card is the target.
- A feature that is not available yet is dimmed in the navigation. Only its card says `Coming soon`.

## Dialog

- For 1 short decision that must stop the work. Use a page or a panel for detail. Never open a dialog from a dialog. The buttons name the actions, such as `Delete 3 orders` and `Keep them`.
