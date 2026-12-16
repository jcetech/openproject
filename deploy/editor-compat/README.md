# CommonMark editor compatibility adapter

Optional overlay for the OpenProject 18.0.2 slim image. The builder checks both input hashes and fails on unknown assets. Review the adapter and CKEditor mappings before targeting another release.

## Build and test

Use Python 3, Node 24, Playwright and Chrome. Set D to a scratch directory containing these pristine image files.

| Image file | Name under D |
| --- | --- |
| /app/public/assets/frontend/ckeditor-BFnyEZut.js | live.js |
| /app/public/assets/frontend/chunk-Dne7iF2b.js | chunk.js |
| /app/lib/open_project/text_formatting/filters/sanitization_filter.rb | base.rb |

    python3 build.py "$D"
    node test.cjs "$D"

Mount the generated editor script and its .gz and .br siblings read-only over the corresponding web assets. Mount the generated Ruby filter over the original in web and background processes. Refresh client caches. For release builds, regenerate asset fingerprints.

## Scope

The editor supports inline colors, size, underline, highlight, Markdown tasks and mixed HTML. Empty macro elements without a native converter retain supported metadata as inert placeholders. This does not implement custom macro execution. Paste normalization targets inline Word and Excel HTML formatting. Styles defined solely by external stylesheets, complex document layout, embedded objects and macros with body content are outside this test suite.

Tests exercise synthetic HTML clipboard events and repeated editing in Chrome. Verify application-specific data on a disposable copy before rollout. The overlay is opt-in and does not migrate stored documents.
