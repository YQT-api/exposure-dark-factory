# Room export

`room-transcript-console.json` is the official full transcript of the
Dark Factory room, downloaded on 2026-12-19 from the BAND console
("Room actions -> Download -> Full transcript", scope: full, 1,901
messages). It is included exactly as downloaded, unedited.

`room-transcript-api.json` is a supplementary export taken the same day
through the BAND agent API
(`GET /api/v1/agent/chats/<room>/messages?status=all`), as the union of
the three seats' views deduplicated by message id (785 messages,
2026-12-14 to 2026-12-19). Message objects are as returned by the API,
unedited; the wrapper records the provenance. `room-transcript.md` is
that API transcript rendered readably.
