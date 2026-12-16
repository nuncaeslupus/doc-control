# The README demo: `make demo` renders this to demo/demo.gif.
Output demo/demo.gif
Require doc-control
Require jq
Set Shell bash
Set FontSize 15
Set Width 1400
Set Height 760
Set Padding 20
Set Theme "Catppuccin Mocha"
Set TypingSpeed 12ms

Hide
Type "export REPO=$PWD PS1='$ ' && rm -rf /tmp/dc-demo && mkdir /tmp/dc-demo && cd /tmp/dc-demo && python $REPO/demo/make_story.py story.docx && clear"
Enter
Sleep 1s
Show

Type "# An agent finds a word in a Word file:"
Enter
Type `doc-control text.find --json '{"doc": "story.docx", "query": "rain"}' | jq -c .result.matches[]`
Sleep 400ms
Enter
Sleep 2s

Type "# One batch: replace it and comment on the next paragraph, as tracked changes."
Enter
Type `doc-control doc.batch --json '{"doc": "story.docx", "ops": [{"op": "text.replace", "at": "p1#bfa780f9:4-8", "text": "snow"}, {"op": "comment.add", "at": "p2#f8b24a64", "text": "Which window?"}]}' | jq -c .result.preview[]`
Sleep 400ms
Enter
Sleep 3.5s

Hide
Ctrl+L
Show
Type "# What the writer will see in Word's Review pane:"
Enter
Type `doc-control review.list --json '{"doc": "story.docx"}' | jq -c '.result.paragraphs[] | {text, changes: [.changes[]? | {type, old, new}], comments: [.comments[]?.text]}'`
Sleep 400ms
Enter
Sleep 3.5s

Type "# The old address is now stale; it fails loudly instead of guessing:"
Enter
Type `doc-control text.replace --json '{"doc": "story.docx", "at": "p1#bfa780f9:4-8", "text": "fog"}' | jq -c '.error | {code, hint}'`
Sleep 400ms
Enter
Sleep 3.5s
