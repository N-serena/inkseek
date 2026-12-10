# Evaluation set

Pages with transcripts typed by hand, scored with `inkseek eval`. The folder
contents are ignored by git, since the notes are personal; only this file is
tracked. See `docs/DESIGN.md` section 12.

## Layout

Put each exported page next to a `.txt` file holding what is written on it:

```
algebra-03.png   algebra-03.txt     an image, or a PDF with one page
week-5.pdf       week-5.p2.txt      page 2 of a longer PDF
```

A multi-page PDF needs the `.p<N>` part in the transcript name. Pages of the
same PDF without a transcript are ignored.

## Typing a transcript

- Type what is on the page, keeping the writer's spelling and abbreviations.
- Line breaks, spacing and capitals do not count, nor do bullet marks at the
  start of a line or punctuation at the ends of words (commas, full stops,
  quotes). Symbols inside formulas do count.
- Anything in square brackets is ignored on both sides, so leave diagrams out
  or describe them in brackets.
- Type formulas as plain text, the way you would search for them.
- Choose about twenty pages that cover neat and messy writing, prose and
  formulas.

## Running

```
inkseek eval
inkseek eval --engine claude --engine claude:claude-sonnet-5-5
inkseek eval --engine claude --engine openrouter:qwen/qwen3.5-9b
```

Pages are recognized through the app's cache in `data/`, so a page the app has
already processed costs nothing, and a second run of the same engine is free.
