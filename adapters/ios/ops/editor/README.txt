# EDITOR

EDITOR opens files, shows work for review and asks questions after a run.
A Pythonista or Juno install of Forge adds it; EDITOR: portable-forge-editor-op.

It opens files in the Pythonista editor after Forge has printed its run packet, then applies line annotations and selections. This makes Forge able to point the user directly at changed, risky, or interesting code.

Opening and annotating files needs Pythonista. Questions, checks, notes and
previews need Anvil, in Pythonista or Juno.

## Inline visual review in Anvil

Use PREVIEW for visual feedback on generated work.
Anvil displays the attachment alongside its review controls.

    PREVIEW path | optional caption
    REVIEW path | optional caption

Supported attachments include PDFs, raster images, image folders
and source files. Use workspace-relative paths without "..".
Attachments can be generated earlier in the same bundle.
Previewing a Python source file does not execute it.

PREVIEW displays the attachment. Follow it immediately with ASK,
PICK or SCALE to collect specific feedback.

REVIEW displays the attachment and adds an Approve / Reject /
Revise question with an editable comment.

For galleries, generate separate single-page PDFs and place the
relevant questions directly beneath each preview. This lets the
teacher review several designs without opening separate files.

Example body for an EDITOR operation

    PREVIEW projects/example/studies/angles_1.pdf | Triangle designs
    PICK Which need adjustment? | A | B | C | All good
    PREVIEW projects/example/studies/angles_2.pdf | Parallel lines
    PICK Which need adjustment? | D | E | F | All good
    SCALE Overall readability | Poor | Excellent
    ASK Diagram sizing? | Too small | About right | Too large

For a complete worksheet requiring a decision

    REVIEW projects/example/worksheet.pdf | Set A practice

Put these commands between BEGIN_BODY and END_BODY.

Use OPEN when the user needs to open a file or run a script.
Prefer PREVIEW for inline visual comparisons and REVIEW for
approval of a finished document.
## Syntax

    EDITOR
    DELAY: 1.0
    BEGIN_BODY
    FILE scratch/example.py
    CLEAR
    ANNOTATE 10 warning This line needs review.
    SELECT 10
    WAIT 2.0
    FILE scratch/other.py
    ANNOTATE 4 success This file was also touched.
    SELECT 4
    END_BODY

## Body commands

Open a file:

    FILE path/to/file.py

Clear annotations for the current file:

    CLEAR

Annotate a line:

    ANNOTATE line style text

Styles:

    success
    warning
    error
    mark

Select and scroll to a line:

    SELECT line

Pause before the next step:

    WAIT seconds

## Directives

- DELAY: seconds before the first editor action. Default 1.2
- LOAD_DELAY: seconds to wait after opening a file before annotating/selecting. Default 0.9
- STEP_DELAY: seconds between normal annotation/selection actions. Default 0.35
- NEW_TAB: yes/no. Default no
- LOG: optional project-relative log path. Default scratch/editor_op_log.txt

## Safety

EDITOR does not edit files in v0.

It only opens files, clears annotations, adds annotations, and selects lines in the active Pythonista editor. It uses the active editor tab directly so it can work with normal text files as well as Python files.

Future live-edit support should be opt-in and guarded.

## Real review flow

A useful pattern is to run normal Forge ops first, then finish the bundle with EDITOR so Pythonista opens the changed file after the run packet has printed.

In practice this means Forge can patch code, audit it, and then point you directly at the changed region with inline annotations.

This is the basis for a future automatic show-edits flow, where Forge can derive the review plan from touched files, DIFF output, failed RUN_FILE tracebacks, or explicit op indexes.


## Quick open

Open one file as the active editor tab, optionally selecting a line:

    EDITOR
    ARGS: open projects/example/main.py 120

The line is optional. A trailing whole number is always read as the line.
A missing file fails the op with FAILED_NOT_FOUND instead of only logging.
Typical use: finish a bundle that created or patched a script with this, so
the file is already open when the packet lands.


## Show this run

EDITOR can derive a first-pass review from files touched by the current Forge run:

    EDITOR
    ARGS: show run

This opens each touched file, clears old annotations, adds a short review note, selects the first line, and moves through files using the balanced review pacing.

Balanced defaults:

    DELAY: 1.2
    LOAD_DELAY: 0.9
    STEP_DELAY: 0.35
    NEW_TAB: no

By default, show run skips obvious helper noise such as scratch/patch_*, scratch/probe_*, and scratch/*_log.txt files.

Use this to include everything touched by the run:

    EDITOR
    ARGS: show run all

Manual body scripts still work when you need precise line annotations.


## Anvil items

A body may also ask you for things. Anvil shows them on the run's landing
as "Waiting for you", and the answers come back with Copy packet with reply.

    EDITOR
    BEGIN_BODY
    OPEN projects/x/main.py 120
    ASK Did the pin rest at the edge? | yes | no
    PICK Which parts look off? | header | tabs | page
    SCALE How readable is the page now? | unreadable | perfect
    CHECK Force-quit, then open Toolbox
    NOTE The pin now goes home when pushed.
    END_BODY

- OPEN path [line]    one OPEN opens after the landing shows; several show
                      as rows to tap.
- ASK text | a | b    answer buttons; Other is always there for a typed answer.
- PICK text | a | b   several answers can be ticked; the reply lists them.
- SCALE text [| low | high]
                      0-10 chips, words for each end optional; the reply
                      reads 8/10.
- CHECK text          a device check: tick done, or tap couldn't test.
- NOTE text           something to read.

Anvil sees the whole finished run: when it was not clean, OPEN, CHECK,
ASK, PICK and SCALE are held (greyed, not counted; the reply marks them held or skipped),
since a device question about work that did not land is moot. NOTE always
shows. Items are listed in the packet
too. When Anvil is not Forge's presenter, OPEN still opens its file and the
rest are listed in the packet only.
