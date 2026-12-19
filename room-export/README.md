# Room export

`room-transcript-api.json` is the full Dark Factory room transcript
exported on 2026-12-19 through the BAND agent API
(`GET /api/v1/agent/chats/<room>/messages?status=all`), as the union of
the three seats' views deduplicated by message id (785 messages,
2026-12-14 to 2026-12-19). Message objects are as returned by the API,
unedited; the wrapper records the provenance. `room-transcript.md` is
the same transcript rendered readably.

Note: this is an API export, not the BAND console
"Room actions -> Download -> Full transcript" file. If the console
download becomes available it should replace/supplement this export.
